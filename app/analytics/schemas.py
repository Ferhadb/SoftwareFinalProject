"""Response shapes for the analytics endpoints (#19, TECH_TASK section 6.5).

Money is a Decimal with 2 places; in JSON it is a string like "12.40", the same
as expense amounts elsewhere in the API.
"""

from decimal import Decimal

from pydantic import BaseModel

from app.models import Category


class Summary(BaseModel):
    month: str  # "2026-11"
    total: Decimal
    count: int
    average: Decimal  # total / count, 0 for a month without expenses
    top_category: Category | None  # None for a month without expenses


class CategoryShare(BaseModel):
    category: Category
    total: Decimal
    percent: int  # the list's percents add up to exactly 100


class MonthTotal(BaseModel):
    month: str
    total: Decimal  # 0 for a month without expenses


class MerchantTotal(BaseModel):
    merchant: str  # the expense's merchant, or its description if it has none
    total: Decimal
