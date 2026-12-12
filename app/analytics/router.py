"""Analytics endpoints (#19, TECH_TASK section 6.5). All need a logged-in user and
only ever see that user's expenses."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.analytics.schemas import CategoryShare, MerchantTotal, MonthTotal, Summary
from app.analytics.service import AnalyticsService, current_month, get_analytics_service
from app.auth.security import get_current_user
from app.models import User

router = APIRouter(prefix="/analytics", tags=["Analytics"])

CurrentUser = Annotated[User, Depends(get_current_user)]
Service = Annotated[AnalyticsService, Depends(get_analytics_service)]

# "2026-11" same check as /expenses and /budgets. missing means this month
Month = Annotated[
    str | None,
    Query(
        pattern=r"^\d{4}-(0[1-9]|1[0-2])$", description="YYYY-MM, default this month"
    ),
]
Months = Annotated[int, Query(ge=1, le=24, description="How many months, newest last")]
Limit = Annotated[int, Query(ge=1, le=20, description="How many merchants")]


@router.get("/summary", response_model=Summary)
def summary(user: CurrentUser, service: Service, month: Month = None) -> Summary:
    return service.summary(user.id, month or current_month())


@router.get("/by-category", response_model=list[CategoryShare])
def by_category(
    user: CurrentUser, service: Service, month: Month = None
) -> list[CategoryShare]:
    return service.by_category(user.id, month or current_month())


@router.get("/trend", response_model=list[MonthTotal])
def trend(user: CurrentUser, service: Service, months: Months = 6) -> list[MonthTotal]:
    return service.trend(user.id, months)


@router.get("/top-merchants", response_model=list[MerchantTotal])
def top_merchants(
    user: CurrentUser, service: Service, month: Month = None, limit: Limit = 5
) -> list[MerchantTotal]:
    return service.top_merchants(user.id, month or current_month(), limit)
