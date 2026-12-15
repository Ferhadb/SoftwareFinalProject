"""Training the ML model at startup instead of on the first expense."""

import logging

from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app import main
from app.ai import factory
from app.ai.factory import ChainCategorizer, warm_up
from app.ai.rules import RulesCategorizer
from app.core.monads import Maybe
from app.models import Category


class Strategy:
    """A strategy that records calls; with trainable=True it also has warm_up()."""

    def __init__(self, name, trainable=False, fails=False):
        self.name = name
        self.categorize_calls = 0
        self.warm_ups = 0
        self.fails = fails
        if trainable:
            self.warm_up = self._warm_up

    def categorize(self, description):
        self.categorize_calls += 1
        return Maybe.nothing()

    def _warm_up(self):
        self.warm_ups += 1
        if self.fails:
            raise RuntimeError("training data missing")


def test_warms_up_the_trainable_strategies_in_the_chain():
    rules, ml = Strategy("rules"), Strategy("ml", trainable=True)
    assert warm_up(ChainCategorizer([rules, ml])) == ["ml"]
    assert ml.warm_ups == 1


def test_never_categorizes_anything():
    # After #18 a categorize() call could reach the LLM; warm-up must not.
    rules, ml = Strategy("rules"), Strategy("ml", trainable=True)
    warm_up(ChainCategorizer([rules, ml]))
    assert rules.categorize_calls == ml.categorize_calls == 0


def test_warms_up_a_single_strategy():
    ml = Strategy("ml", trainable=True)
    assert warm_up(ml) == ["ml"]


def test_rules_need_no_warm_up():
    assert warm_up(RulesCategorizer()) == []


def test_background_warm_up_trains_and_logs(monkeypatch, caplog):
    ml = Strategy("ml", trainable=True)
    monkeypatch.setattr(factory, "get_categorizer", lambda: ml)
    with caplog.at_level(logging.INFO, logger="app.ai.factory"):
        factory.warm_up_in_background().join(timeout=10)
    assert ml.warm_ups == 1
    assert "ml ready" in caplog.text


def test_background_warm_up_failure_is_logged_not_raised(monkeypatch, caplog):
    broken = Strategy("ml", trainable=True, fails=True)
    monkeypatch.setattr(factory, "get_categorizer", lambda: broken)
    with caplog.at_level(logging.WARNING, logger="app.ai.factory"):
        factory.warm_up_in_background().join(timeout=10)
    assert "warm-up failed" in caplog.text


def test_categorizer_that_cannot_be_built_is_logged_not_raised(monkeypatch, caplog):
    def not_ready():
        raise NotImplementedError("the 'llm' categorizer is not implemented yet")

    monkeypatch.setattr(factory, "get_categorizer", not_ready)
    with caplog.at_level(logging.WARNING, logger="app.ai.factory"):
        assert factory.warm_up_in_background() is None
    assert "could not be built" in caplog.text


def test_warming_up_the_real_chain_never_calls_the_llm(llm_requests):
    from app.ai.factory import build_categorizer
    from app.ai.ml import MLCategorizer

    chain = build_categorizer("chain")
    chain.strategies[1] = MLCategorizer(
        [("Bravo", Category.FOOD), ("Bolt", Category.TRANSPORT)]
    )
    assert warm_up(chain) == ["ml"]
    assert llm_requests == []


def test_app_startup_starts_the_warm_up(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(main, "engine", create_engine(f"sqlite:///{tmp_path}/t.db"))
    monkeypatch.setattr(main, "warm_up_in_background", lambda: calls.append(1))
    with TestClient(main.app):  # "with" runs the startup code (lifespan)
        pass
    assert calls == [1]
