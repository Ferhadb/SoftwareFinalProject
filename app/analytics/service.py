"""Analytics (#19, TECH_TASK section 6.5): totals, category split, trend, top merchants.

Every number comes from the ExpenseRepository's SQL aggregates; nothing here
loads expense rows. The service only combines those results: averages,
percents, and the empty months the trend has to show as 0.
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated

from fastapi import Depends

from app.analytics.schemas import CategoryShare, MerchantTotal, MonthTotal, Summary
from app.models import Category
from app.repositories import get_expense_repo
from app.repositories.expense_repo import ExpenseRepository

ZERO = Decimal("0.00")
CENT = Decimal("0.01")


def current_month(today: date | None = None) -> str:
    today = today or date.today()
    return f"{today.year:04d}-{today.month:02d}"


def last_months(months: int, today: date | None = None) -> list[str]:
    """The last `months` months up to and including today's, oldest first."""
    today = today or date.today()
    newest = today.year * 12 + today.month - 1  # months since year 0
    return [
        f"{index // 12:04d}-{index % 12 + 1:02d}"
        for index in range(newest - months + 1, newest + 1)
    ]


def whole_percents(totals: list[Decimal]) -> list[int]:
    """Whole-number percents of each total that add up to exactly 100.

    Rounding each share on its own can give 99 or 101 (three equal shares are
    33.3 each). Largest remainder method: round every share down, then give the
    missing points, one each, to the shares that lost the most in rounding. On
    a tie, the larger total (earlier in the list) gets the point.
    """
    grand = sum(totals, ZERO)
    if grand == 0:
        return [0] * len(totals)
    exact = [total * 100 / grand for total in totals]
    result = [int(share) for share in exact]  # rounded down: shares are >= 0
    missing = 100 - sum(result)
    by_loss = sorted(range(len(exact)), key=lambda i: (-(exact[i] - result[i]), i))
    for i in by_loss[:missing]:
        result[i] += 1
    return result


class AnalyticsService:
    def __init__(self, expenses: ExpenseRepository) -> None:
        self.expenses = expenses

    def by_category(self, user_id: int, month: str) -> list[CategoryShare]:
        """Largest total first; equal totals in alphabetical order."""
        totals = self.expenses.totals_by_category(user_id, month)
        ordered = sorted(totals.items(), key=lambda item: (-item[1], item[0].value))
        percents = whole_percents([total for _, total in ordered])
        return [
            CategoryShare(category=category, total=total, percent=percent)
            for (category, total), percent in zip(ordered, percents, strict=True)
        ]

    def summary(self, user_id: int, month: str) -> Summary:
        shares = self.by_category(user_id, month)
        total = sum((share.total for share in shares), ZERO)
        count = self.expenses.count_for_month(user_id, month)
        average = (total / count).quantize(CENT, ROUND_HALF_UP) if count else ZERO
        top: Category | None = shares[0].category if shares else None
        return Summary(
            month=month, total=total, count=count, average=average, top_category=top
        )

    def trend(
        self, user_id: int, months: int, today: date | None = None
    ) -> list[MonthTotal]:
        """One entry per month, oldest first; months without expenses are 0."""
        totals = dict(self.expenses.totals_by_month(user_id, months, today=today))
        return [
            MonthTotal(month=month, total=totals.get(month, ZERO))
            for month in last_months(months, today)
        ]

    def top_merchants(
        self, user_id: int, month: str, limit: int
    ) -> list[MerchantTotal]:
        return [
            MerchantTotal(merchant=merchant, total=total)
            for merchant, total in self.expenses.top_merchants(user_id, month, limit)
        ]


def get_analytics_service(
    expenses: Annotated[ExpenseRepository, Depends(get_expense_repo)],
) -> AnalyticsService:
    return AnalyticsService(expenses)
