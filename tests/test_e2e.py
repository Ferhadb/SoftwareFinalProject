"""End-to-end: the demo flow from TECH_TASK section 14, through the real API."""

from collections import defaultdict

import pytest

from app.budgets.observers import BudgetAlertObserver
from app.core.events import ExpenseCreated, bus
from app.repositories import AlertRepository, BudgetRepository, ExpenseRepository


@pytest.fixture
def alerts_on(db, monkeypatch):
    """Subscribe the alert observer to the real bus, using the test session."""
    monkeypatch.setattr(bus, "_handlers", defaultdict(list))
    observer = BudgetAlertObserver(
        BudgetRepository(db), ExpenseRepository(db), AlertRepository(db)
    )
    bus.subscribe(ExpenseCreated, observer)


def sign_up(client, email):
    body = {"email": email, "password": "password123"}
    assert client.post("/auth/register", json=body).status_code == 201
    login = client.post(
        "/auth/login", data={"username": email, "password": "password123"}
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_demo_flow(client, alerts_on):
    headers = sign_up(client, "demo@example.com")

    # Add "Starbucks 6.50" from free text: parsed and categorized.
    r = client.post("/expenses", json={"text": "Starbucks 6.50"}, headers=headers)
    assert r.status_code == 201
    assert r.json()["category"] == "Food"
    assert r.json()["category_source"] == "rules"
    assert r.json()["amount"] == "6.50"

    # Budget of 10 for Food: 6.50 is 65%, no alert yet.
    assert (
        client.put(
            "/budgets/Food", json={"monthly_limit": "10.00"}, headers=headers
        ).status_code
        == 200
    )
    assert client.get("/alerts", headers=headers).json() == []

    # Second expense crosses 80%, third crosses 100%.
    client.post("/expenses", json={"text": "Starbucks 2.00"}, headers=headers)
    client.post("/expenses", json={"text": "Starbucks 3.00"}, headers=headers)
    alerts = client.get("/alerts", headers=headers).json()
    assert sorted(a["level"] for a in alerts) == [80, 100]

    # More spending does not repeat an alert for the same level and month.
    client.post("/expenses", json={"text": "Starbucks 1.00"}, headers=headers)
    assert len(client.get("/alerts", headers=headers).json()) == 2

    status = client.get("/budgets/status", headers=headers).json()
    assert status[0]["category"] == "Food"
    assert status[0]["level"] == "exceeded"

    # Dashboard numbers agree with the expenses.
    month = client.get("/expenses", headers=headers).json()[0]["occurred_on"][:7]
    summary = client.get(f"/analytics/summary?month={month}", headers=headers).json()
    assert summary["count"] == 4
    assert summary["total"] == "12.50"
    assert summary["top_category"] == "Food"
    shares = client.get(f"/analytics/by-category?month={month}", headers=headers)
    assert shares.json() == [{"category": "Food", "total": "12.50", "percent": 100}]
    trend = client.get("/analytics/trend?months=6", headers=headers).json()
    assert len(trend) == 6
    assert trend[-1] == {"month": month, "total": "12.50"}


def test_manual_category_correction(client):
    headers = sign_up(client, "fix@example.com")
    created = client.post(
        "/expenses", json={"text": "Starbucks 6.50"}, headers=headers
    ).json()

    r = client.patch(
        f"/expenses/{created['id']}", json={"category": "Other"}, headers=headers
    )
    assert r.status_code == 200
    assert r.json()["category"] == "Other"
    assert r.json()["category_source"] == "manual"


def test_users_cannot_see_each_others_data(client):
    alice = sign_up(client, "alice@example.com")
    bob = sign_up(client, "bob@example.com")
    expense = client.post(
        "/expenses", json={"text": "Uber 12.40"}, headers=alice
    ).json()
    client.put("/budgets/Transport", json={"monthly_limit": "50"}, headers=alice)

    assert client.get(f"/expenses/{expense['id']}", headers=bob).status_code == 404
    assert client.delete(f"/expenses/{expense['id']}", headers=bob).status_code == 404
    assert client.get("/expenses", headers=bob).json() == []
    assert client.get("/budgets", headers=bob).json() == []
    assert client.get("/alerts", headers=bob).json() == []
    summary = client.get("/analytics/summary", headers=bob).json()
    assert summary["count"] == 0


@pytest.mark.parametrize(
    "method, path",
    [
        ("get", "/expenses"),
        ("get", "/budgets"),
        ("get", "/budgets/status"),
        ("get", "/alerts"),
        ("get", "/analytics/summary"),
        ("get", "/analytics/trend"),
        ("get", "/auth/me"),
    ],
)
def test_protected_routes_need_a_token(client, method, path):
    assert getattr(client, method)(path).status_code == 401


def test_bad_input_is_rejected_not_crashed(client):
    headers = sign_up(client, "bad@example.com")

    assert client.post(
        "/expenses", json={"text": "no amount"}, headers=headers
    ).status_code in (400, 422)
    assert client.post(
        "/expenses", json={"text": "Uber -5"}, headers=headers
    ).status_code in (400, 422)
    assert (
        client.put(
            "/budgets/Food", json={"monthly_limit": "0"}, headers=headers
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/auth/register",
            json={"email": "bad@example.com", "password": "password123"},
        ).status_code
        == 409
    )
    wrong = client.post(
        "/auth/login", data={"username": "bad@example.com", "password": "nope-nope"}
    )
    assert wrong.status_code == 401
