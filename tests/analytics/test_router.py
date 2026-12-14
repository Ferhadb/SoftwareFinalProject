from datetime import date

import pytest

from app.analytics.service import current_month, last_months
from app.auth.security import create_access_token
from app.core.config import Settings, get_settings
from app.main import app
from app.models import Category

TEST_SETTINGS = Settings(
    _env_file=None,
    jwt_secret="analytics-test-secret-at-least-32-bytes",
)
ENDPOINTS = [
    "/analytics/summary",
    "/analytics/by-category",
    "/analytics/trend",
    "/analytics/top-merchants",
]


@pytest.fixture
def api(client):
    app.dependency_overrides[get_settings] = lambda: TEST_SETTINGS
    return client  # the client fixture clears the override afterwards


def auth_headers(user):
    token = create_access_token(user.id, settings=TEST_SETTINGS)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def user(make_user):
    return make_user()


@pytest.fixture
def get(api, user):
    """GET as the logged-in user; returns the JSON body after checking 200."""

    def _get(path, **params):
        response = api.get(path, params=params, headers=auth_headers(user))
        assert response.status_code == 200, response.text
        return response.json()

    return _get


@pytest.fixture
def november(user, make_expense):
    make_expense(user, 50, "Bravo", Category.FOOD, date(2026, 11, 2))
    make_expense(user, 30, "Araz", Category.FOOD, date(2026, 11, 3))
    make_expense(user, 20, "Bolt", Category.TRANSPORT, date(2026, 11, 4))


@pytest.mark.parametrize("path", ENDPOINTS)
def test_requires_login(api, path):
    assert api.get(path).status_code == 401


def test_summary(get, november):
    assert get("/analytics/summary", month="2026-11") == {
        "month": "2026-11",
        "total": "100.00",
        "count": 3,
        "average": "33.33",
        "top_category": "Food",
    }


def test_summary_of_an_empty_month(get):
    assert get("/analytics/summary", month="2026-01") == {
        "month": "2026-01",
        "total": "0.00",
        "count": 0,
        "average": "0.00",
        "top_category": None,
    }


def test_month_defaults_to_this_month(get, user, make_expense):
    make_expense(user, 12, "today", Category.HEALTH, date.today())
    body = get("/analytics/summary")
    assert body["month"] == current_month()
    assert (body["count"], body["total"]) == (1, "12.00")
    assert get("/analytics/by-category")[0]["category"] == "Health"
    assert get("/analytics/top-merchants")[0]["merchant"] == "today"


def test_by_category(get, november):
    assert get("/analytics/by-category", month="2026-11") == [
        {"category": "Food", "total": "80.00", "percent": 80},
        {"category": "Transport", "total": "20.00", "percent": 20},
    ]


def test_trend_has_one_entry_per_month_ending_this_month(get, user, make_expense):
    make_expense(user, 9, "today", Category.FOOD, date.today())
    body = get("/analytics/trend")
    assert [t["month"] for t in body] == last_months(6)
    assert [t["total"] for t in body] == ["0.00"] * 5 + ["9.00"]
    assert len(get("/analytics/trend", months=3)) == 3


def test_top_merchants(get, november):
    assert get("/analytics/top-merchants", month="2026-11", limit=2) == [
        {"merchant": "Bravo", "total": "50.00"},
        {"merchant": "Araz", "total": "30.00"},
    ]


def test_never_shows_another_users_expenses(get, make_user, make_expense):
    other = make_user("other@example.com")
    make_expense(other, 999, "Not yours", Category.BILLS, date(2026, 11, 5))
    make_expense(other, 999, "Not yours", Category.BILLS, date.today())

    assert get("/analytics/summary", month="2026-11")["count"] == 0
    assert get("/analytics/by-category", month="2026-11") == []
    assert get("/analytics/top-merchants", month="2026-11") == []
    assert {t["total"] for t in get("/analytics/trend")} == {"0.00"}


@pytest.mark.parametrize(
    ("path", "params"),
    [
        ("/analytics/summary", {"month": "2026-13"}),
        ("/analytics/summary", {"month": "november"}),
        ("/analytics/by-category", {"month": "2026-1"}),
        ("/analytics/top-merchants", {"month": "26-11"}),
        ("/analytics/trend", {"months": 0}),
        ("/analytics/trend", {"months": 25}),
        ("/analytics/trend", {"months": "six"}),
        ("/analytics/top-merchants", {"limit": 0}),
        ("/analytics/top-merchants", {"limit": 21}),
    ],
)
def test_rejects_bad_parameters(api, user, path, params):
    response = api.get(path, params=params, headers=auth_headers(user))
    assert response.status_code == 422
