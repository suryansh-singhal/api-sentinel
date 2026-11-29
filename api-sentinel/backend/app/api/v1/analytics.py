from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession, Range
from app.schemas.analytics import EndpointOverviewItem, SummaryRead, TimeseriesRead
from app.schemas.common import ErrorResponse
from app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["Analytics"], responses={401: {"model": ErrorResponse}})


@router.get("/summary", response_model=SummaryRead, summary="Dashboard summary")
def summary(user: CurrentUser, db: DbSession, window: Range) -> SummaryRead:
    return AnalyticsService(db).summary(user.id, window.start, window.end)


@router.get(
    "/timeseries",
    response_model=TimeseriesRead,
    responses={404: {"model": ErrorResponse}},
    summary="Response time and uptime over time",
)
def timeseries(
    user: CurrentUser,
    db: DbSession,
    window: Range,
    endpoint_id: Annotated[int | None, Query(ge=1, le=2_147_483_647)] = None,
) -> TimeseriesRead:
    return AnalyticsService(db).timeseries(user.id, window.start, window.end, endpoint_id)


@router.get("/endpoints", response_model=list[EndpointOverviewItem], summary="Per-endpoint status overview")
def endpoint_overview(user: CurrentUser, db: DbSession, window: Range) -> list[EndpointOverviewItem]:
    return AnalyticsService(db).overview(user.id, window.start, window.end)
