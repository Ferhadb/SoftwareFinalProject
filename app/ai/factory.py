"""Factory that builds the categorizer chosen by the CATEGORIZER setting."""

import logging
import threading
import time
from collections.abc import Callable, Iterable
from functools import lru_cache

from app.ai.base import CategorizerStrategy
from app.ai.llm import HttpLLMAdapter, LLMCategorizer
from app.ai.ml import MLCategorizer
from app.ai.rules import RulesCategorizer
from app.core.config import get_settings
from app.core.monads import Maybe
from app.models import Category

log = logging.getLogger(__name__)


class ChainCategorizer:
    """Tries each strategy in order and returns the first non-Nothing result."""

    name = "chain"

    def __init__(self, strategies: Iterable[CategorizerStrategy]) -> None:
        self.strategies = list(strategies)

    def categorize_with_source(self, description: str) -> Maybe[tuple[Category, str]]:
        """Like categorize(), but also says which strategy decided.

        The expense service needs this to fill category_source.
        """
        for strategy in self.strategies:
            result = strategy.categorize(description)
            if not result.is_nothing():
                return result.map(lambda category, s=strategy: (category, s.name))
        return Maybe.nothing()

    def categorize(self, description: str) -> Maybe[Category]:
        return self.categorize_with_source(description).map(lambda pair: pair[0])


def categorize_with_source(
    categorizer: CategorizerStrategy, description: str
) -> Maybe[tuple[Category, str]]:
    """Category plus the name of the strategy that decided, for any categorizer.

    Works whether CATEGORIZER is a single strategy (e.g. the default "rules")
    or the chain, so the expense service needs only this one call.
    """
    if isinstance(categorizer, ChainCategorizer):
        return categorizer.categorize_with_source(description)
    return categorizer.categorize(description).map(
        lambda category: (category, categorizer.name)
    )


def _llm() -> LLMCategorizer:
    return LLMCategorizer(HttpLLMAdapter.from_settings(get_settings()))


_BUILDERS: dict[str, Callable[[], CategorizerStrategy]] = {
    "rules": RulesCategorizer,
    "ml": MLCategorizer,
    "llm": _llm,
    # Cheapest first: rules are instant, ML takes a millisecond, the LLM a
    # network call. Each only sees what the ones before it could not decide.
    "chain": lambda: ChainCategorizer([RulesCategorizer(), MLCategorizer(), _llm()]),
}


def build_categorizer(kind: str) -> CategorizerStrategy:
    try:
        builder = _BUILDERS[kind]
    except KeyError:
        raise ValueError(f"unknown categorizer: '{kind}'") from None
    return builder()


@lru_cache  # built once per process, like get_settings (Singleton)
def get_categorizer() -> CategorizerStrategy:
    """FastAPI dependency: the categorizer selected by settings.

    Tests that change CATEGORIZER must call get_categorizer.cache_clear().
    """
    return build_categorizer(get_settings().categorizer)


def warm_up(categorizer: CategorizerStrategy) -> list[str]:
    """Train every strategy that needs training, without categorizing anything.

    Returns the names of the strategies it trained. It never calls
    categorize(), so it can't send a request to the LLM.
    """
    if isinstance(categorizer, ChainCategorizer):
        strategies = categorizer.strategies
    else:
        strategies = [categorizer]
    trained = []
    for strategy in strategies:
        prepare = getattr(strategy, "warm_up", None)  # only ML has it today
        if prepare is not None:
            prepare()
            trained.append(strategy.name)
    return trained


def warm_up_in_background() -> threading.Thread | None:
    """At app startup: train the configured categorizer in a background thread.

    The categorizer is built here, before the app takes requests, so requests
    and the warm-up use the same instance (two threads calling an lru_cache
    function at once can build it twice). Only the training runs in the thread,
    so startup and the /health check don't wait for it. A failure is logged and
    the model then trains on first use, as before.
    """
    try:
        categorizer = get_categorizer()
    except Exception:
        log.warning("categorizer could not be built for warm-up", exc_info=True)
        return None
    thread = threading.Thread(
        target=_warm_up_and_log,
        args=(categorizer,),
        name="categorizer-warm-up",
        daemon=True,  # never keeps the process alive on shutdown
    )
    thread.start()
    return thread


def _warm_up_and_log(categorizer: CategorizerStrategy) -> None:
    started = time.perf_counter()
    try:
        trained = warm_up(categorizer)
    except Exception:
        log.warning("categorizer warm-up failed; it trains on first use", exc_info=True)
        return
    if trained:
        log.info(
            "categorizer warm-up: %s ready in %.1f s",
            ", ".join(trained),
            time.perf_counter() - started,
        )
