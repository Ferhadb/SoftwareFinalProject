"""End to end: the LLM step through POST /expenses, with a fake LLM client."""

import pytest

from app.ai.factory import ChainCategorizer, get_categorizer
from app.ai.llm import FakeLLMClient, LLMCategorizer, LLMUnavailable
from app.ai.ml import MLCategorizer
from app.ai.rules import RulesCategorizer
from app.auth.security import create_access_token
from app.core.config import Settings, get_settings
from app.main import app
from app.models import Category

TEST_SETTINGS = Settings(
    _env_file=None,
    jwt_secret="llm-api-test-secret-at-least-32-bytes",
)

# A small ML model that knows nothing about "Qwerty", so rules and ML both pass.
ML_ROWS = [("Bravo market", Category.FOOD), ("Bolt ride", Category.TRANSPORT)]


@pytest.fixture
def post_expense(client, make_user):
    token = create_access_token(make_user().id, settings=TEST_SETTINGS)

    def post(text, llm_client):
        chain = ChainCategorizer(
            [RulesCategorizer(), MLCategorizer(ML_ROWS), LLMCategorizer(llm_client)]
        )
        app.dependency_overrides[get_settings] = lambda: TEST_SETTINGS
        app.dependency_overrides[get_categorizer] = lambda: chain
        return client.post(
            "/expenses",
            json={"text": text},
            headers={"Authorization": f"Bearer {token}"},
        )

    return post  # the client fixture clears all overrides afterwards


def test_llm_categorizes_what_rules_and_ml_miss(post_expense):
    response = post_expense("Qwerty 20.00", FakeLLMClient("Entertainment"))
    assert response.status_code == 201
    body = response.json()
    assert body["category"] == "Entertainment"
    assert body["category_source"] == "llm"


def test_llm_outage_still_saves_the_expense(post_expense):
    response = post_expense("Qwerty 20.00", FakeLLMClient(error=LLMUnavailable("down")))
    assert response.status_code == 201
    body = response.json()
    assert body["category"] == "Other"
    assert body["category_source"] == "fallback"
