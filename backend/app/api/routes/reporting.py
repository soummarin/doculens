"""Dashboard and analytics."""

from datetime import date, timedelta

from fastapi import APIRouter

from app.api.deps import SessionDep, ZoneDep
from app.core.database import utcnow
from app.core.errors import AppError
from app.schemas.reporting import AnalyticsResponse, DashboardResponse
from app.services import reporting

router = APIRouter(tags=["reporting"])


@router.get("/dashboard", response_model=DashboardResponse, summary="Workspace overview")
def dashboard(session: SessionDep, zone: ZoneDep) -> DashboardResponse:
    return reporting.dashboard(session, zone)


@router.get("/analytics", response_model=AnalyticsResponse, summary="Processing and review figures for a date range")
def analytics(
    session: SessionDep, zone: ZoneDep, from_date: date | None = None, to_date: date | None = None
) -> AnalyticsResponse:
    last = to_date or utcnow().astimezone(zone).date()
    first = from_date or last - timedelta(days=29)
    if first > last:
        raise AppError("The start date is after the end date.", code="invalid_range")
    if (last - first).days > 1100:
        raise AppError("Choose a range of three years or less.", code="invalid_range")
    return reporting.analytics(session, first, last, zone)
