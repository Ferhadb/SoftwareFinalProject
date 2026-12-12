import random
from datetime import date
from decimal import Decimal

import pytest

from app.analytics.service import (
    AnalyticsService,
    current_month,
    last_months,
    whole_percents,
)
from app.models import Category
from app.repositories import ExpenseRepository

NOV = "2026-11"


@pytest.fixture
def service(db):
    return AnalyticsService(ExpenseRepository(db))


@pytest.fixture
def user(make_user):
    return make_user()


# helpers


def test_current_month():
    assert current_month(date(2026, 1, 31)) == "2026-01"


def test_last_months_oldest_first_across_a_year():
    assert last_months(3, today=date(2026, 1, 10)) == ["2025-11", "2025-12", "2026-01"]


def test_last_months_one():
    assert last_months(1, today=date(2026, 11, 15)) == ["2026-11"]


@pytest.mark.parametrize(
    ("totals", "expected"),
    [
        (["10"], [100]),
        (["1", "1", "1"], [34, 33, 33]),  # 33.3 each: rounding alone gives 99
        (["50", "25", "25"], [50, 25, 25]),
        (["2", "1"], [67, 33]),  # 66.67 rounds up, 33.33 down
        (["99.99", "0.01"], [100, 0]),
        ([], []),
    ],
)
def test_whole_percents(totals, expected):
    assert whole_percents([Decimal(t) for t in totals]) == expected


def test_whole_percents_always_add_up_to_100():
    rng = random.Random(19)
    for _ in range(500):
        totals = [
            Decimal(rng.randint(1, 100_000)) / 100 for _ in range(rng.randint(1, 8))
        ]
        assert sum(whole_percents(totals)) == 100


# summary


def test_summary(service, user, make_expense):
    make_expense(user, 10, "Bravo", Category.FOOD, date(2026, 11, 1))
    make_expense(user, 5, "Araz", Category.FOOD, date(2026, 11, 2))
    make_expense(user, 3.33, "Bolt", Category.TRANSPORT, date(2026, 11, 3))

    s = service.summary(user.id, NOV)

    assert s.month == NOV
    assert s.total == Decimal("18.33")
    assert s.count == 3
    assert s.average == Decimal("6.11")
    assert s.top_category == Category.FOOD


@pytest.mark.parametrize(
    ("amounts", "average"),
    [
        (["9.98", "0.01", "0.01"], "3.33"),  # 10.00 / 3 = 3.333...
        (["0.02", "0.03"], "0.03"),  # 0.05 / 2 = 0.025: half rounds up, not to even
    ],
)
def test_summary_rounds_the_average_to_cents(
    service, user, make_expense, amounts, average
):
    for day, amount in enumerate(amounts, start=1):
        make_expense(user, Decimal(amount), "x", Category.FOOD, date(2026, 11, day))
    assert service.summary(user.id, NOV).average == Decimal(average)


def test_summary_of_an_empty_month(service, user):
    s = service.summary(user.id, NOV)
    assert (s.total, s.count, s.average, s.top_category) == (
        Decimal("0.00"),
        0,
        Decimal("0.00"),
        None,
    )


def test_summary_counts_only_this_user_and_month(
    service, user, make_user, make_expense
):
    make_expense(user, 4, "x", Category.FOOD, date(2026, 11, 5))
    make_expense(user, 100, "y", Category.BILLS, date(2026, 10, 31))  # other month
    make_expense(make_user("b@x.com"), 50, "z", Category.BILLS, date(2026, 11, 5))
    s = service.summary(user.id, NOV)
    assert (s.total, s.count, s.top_category) == (Decimal("4.00"), 1, Category.FOOD)


def test_top_category_tie_is_alphabetical(service, user, make_expense):
    make_expense(user, 5, "x", Category.TRANSPORT, date(2026, 11, 1))
    make_expense(user, 5, "y", Category.BILLS, date(2026, 11, 2))
    assert service.summary(user.id, NOV).top_category == Category.BILLS


# by category


def test_by_category_sorted_with_percents(service, user, make_expense):
    make_expense(user, 20, "x", Category.BILLS, date(2026, 11, 1))
    make_expense(user, 50, "y", Category.FOOD, date(2026, 11, 2))
    make_expense(user, 30, "z", Category.FOOD, date(2026, 11, 3))
    make_expense(user, 100, "w", Category.SHOPPING, date(2026, 11, 4))

    got = [(s.category, s.total, s.percent) for s in service.by_category(user.id, NOV)]

    assert got == [
        (Category.SHOPPING, Decimal("100.00"), 50),
        (Category.FOOD, Decimal("80.00"), 40),
        (Category.BILLS, Decimal("20.00"), 10),
    ]


def test_by_category_one_category_is_100_percent(service, user, make_expense):
    make_expense(user, 7, "x", Category.HEALTH, date(2026, 11, 1))
    assert [s.percent for s in service.by_category(user.id, NOV)] == [100]


def test_by_category_percents_add_up_to_100(service, user, make_expense):
    for category in (Category.FOOD, Category.BILLS, Category.HEALTH):
        make_expense(user, 10, "x", category, date(2026, 11, 1))
    assert sum(s.percent for s in service.by_category(user.id, NOV)) == 100


def test_by_category_of_an_empty_month(service, user):
    assert service.by_category(user.id, NOV) == []


# trend


def test_trend_fills_empty_months_with_zero(service, user, make_expense):
    make_expense(user, 1, "too old", Category.FOOD, date(2026, 5, 31))
    make_expense(user, 2, "a", Category.FOOD, date(2026, 7, 10))
    make_expense(user, 4, "b", Category.FOOD, date(2026, 9, 1))
    make_expense(user, 8, "c", Category.BILLS, date(2026, 9, 30))

    got = service.trend(user.id, 6, today=date(2026, 11, 15))

    assert [(t.month, t.total) for t in got] == [
        ("2026-06", Decimal("0.00")),
        ("2026-07", Decimal("2.00")),
        ("2026-08", Decimal("0.00")),
        ("2026-09", Decimal("12.00")),
        ("2026-10", Decimal("0.00")),
        ("2026-11", Decimal("0.00")),
    ]


def test_trend_across_a_year(service, user, make_expense):
    make_expense(user, 3, "dec", Category.FOOD, date(2025, 12, 5))
    got = service.trend(user.id, 3, today=date(2026, 1, 10))
    assert [(t.month, t.total) for t in got] == [
        ("2025-11", Decimal("0.00")),
        ("2025-12", Decimal("3.00")),
        ("2026-01", Decimal("0.00")),
    ]


def test_trend_without_any_expenses_is_all_zero(service, user):
    got = service.trend(user.id, 2, today=date(2026, 11, 15))
    assert [t.total for t in got] == [Decimal("0.00"), Decimal("0.00")]


# top merchants


def test_top_merchants(service, user, make_expense):
    make_expense(
        user, 5, "Latte", Category.FOOD, date(2026, 11, 1), merchant="Starbucks"
    )
    make_expense(
        user, 6, "Latte", Category.FOOD, date(2026, 11, 2), merchant="Starbucks"
    )
    make_expense(user, 4, "Bolt", Category.TRANSPORT, date(2026, 11, 3))
    make_expense(user, 1, "Gum", Category.FOOD, date(2026, 11, 4))

    got = service.top_merchants(user.id, NOV, limit=2)

    assert [(m.merchant, m.total) for m in got] == [
        ("Starbucks", Decimal("11.00")),
        ("Bolt", Decimal("4.00")),
    ]


def test_top_merchants_of_an_empty_month(service, user):
    assert service.top_merchants(user.id, NOV, limit=5) == []
