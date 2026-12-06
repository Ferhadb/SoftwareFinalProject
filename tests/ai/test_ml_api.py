"""End to end: an expense the rules miss is categorized by ML through the API."""

import pytest

from app.ai.factory import build_categorizer, get_categorizer
from app.auth.security import create_access_token
from app.core.config import Settings, get_settings
from app.main import app

TEST_SETTINGS = Settings(
    _env_file=None,
    jwt_secret="ml-api-test-secret-at-least-32-bytes",
)


@pytest.fixture
def chain_client(client):
    chain = build_categorizer("chain")
    app.dependency_overrides[get_settings] = lambda: TEST_SETTINGS
    app.dependency_overrides[get_categorizer] = lambda: chain
    return client  # the client fixture clears all overrides afterwards


def test_ml_categorizes_what_rules_miss(chain_client, make_user):
    user = make_user()
    token = create_access_token(user.id, settings=TEST_SETTINGS)

    response = chain_client.post(
        "/expenses",
        json={"text": "OBA MARKET 5.00"},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["category"] == "Food"
    assert body["category_source"] == "ml"
