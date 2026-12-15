import pytest

from app.ai import factory
from app.ai.factory import ChainCategorizer, build_categorizer, get_categorizer
from app.ai.llm import LLMCategorizer
from app.ai.ml import MLCategorizer
from app.ai.rules import RulesCategorizer
from app.core.config import Settings
from app.core.monads import Maybe
from app.models import Category


class FakeStrategy:
    def __init__(self, name, result):
        self.name = name
        self.result = result
        self.calls = 0

    def categorize(self, description):
        self.calls += 1
        return self.result


def test_build_rules():
    assert isinstance(build_categorizer("rules"), RulesCategorizer)


def test_build_ml():
    assert isinstance(build_categorizer("ml"), MLCategorizer)


def test_build_chain_is_rules_then_ml_then_llm():
    chain = build_categorizer("chain")
    assert isinstance(chain, ChainCategorizer)
    assert [type(s) for s in chain.strategies] == [
        RulesCategorizer,
        MLCategorizer,
        LLMCategorizer,
    ]


def test_unknown_kind_raises():
    with pytest.raises(ValueError):
        build_categorizer("magic")


def test_build_llm():
    assert isinstance(build_categorizer("llm"), LLMCategorizer)


def test_llm_without_a_key_gives_nothing_and_makes_no_request(
    monkeypatch, llm_requests
):
    monkeypatch.setattr(
        factory, "get_settings", lambda: Settings(_env_file=None, llm_api_key=None)
    )
    assert build_categorizer("llm").categorize("Karting").is_nothing()
    assert llm_requests == []


def test_chain_falls_back_to_ml_when_rules_miss():
    # No rule keyword in "OBA MARKET 12", but the seed CSV has OBA rows.
    chain = build_categorizer("chain")
    assert chain.categorize_with_source("OBA MARKET 12") == Maybe.of(
        (Category.FOOD, "ml")
    )


def test_chain_returns_first_match_and_stops():
    first = FakeStrategy("rules", Maybe.nothing())
    second = FakeStrategy("ml", Maybe.of(Category.FOOD))
    third = FakeStrategy("llm", Maybe.of(Category.OTHER))
    chain = ChainCategorizer([first, second, third])

    assert chain.categorize("anything") == Maybe.of(Category.FOOD)
    assert third.calls == 0


def test_chain_reports_which_strategy_decided():
    chain = ChainCategorizer(
        [
            FakeStrategy("rules", Maybe.nothing()),
            FakeStrategy("ml", Maybe.of(Category.FOOD)),
        ]
    )
    assert chain.categorize_with_source("x") == Maybe.of((Category.FOOD, "ml"))


def test_chain_returns_nothing_when_all_fail():
    chain = ChainCategorizer([FakeStrategy("rules", Maybe.nothing())])
    assert chain.categorize("x").is_nothing()
    assert chain.categorize_with_source("x").is_nothing()


def test_get_categorizer_uses_settings(monkeypatch):
    monkeypatch.setattr(
        factory,
        "get_settings",
        lambda: Settings(_env_file=None, categorizer="chain"),
    )
    assert isinstance(get_categorizer(), ChainCategorizer)


def test_helper_works_with_a_single_strategy():
    rules = build_categorizer("rules")
    assert factory.categorize_with_source(rules, "Bolt ride") == Maybe.of(
        (Category.TRANSPORT, "rules")
    )


def test_helper_works_with_the_chain():
    chain = build_categorizer("chain")
    assert factory.categorize_with_source(chain, "Netflix") == Maybe.of(
        (Category.SUBSCRIPTIONS, "rules")
    )


def test_helper_returns_nothing_when_no_match():
    rules = build_categorizer("rules")
    assert factory.categorize_with_source(rules, "random thing").is_nothing()


@pytest.fixture(autouse=True)
def fresh_categorizer_cache():
    get_categorizer.cache_clear()
    yield
    get_categorizer.cache_clear()


def test_get_categorizer_is_built_once():
    assert get_categorizer() is get_categorizer()
