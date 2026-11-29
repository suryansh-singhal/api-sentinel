from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession, OptionalRange, Pagination, ResourceId, SortOrder
from app.schemas.common import ErrorResponse, Page
from app.schemas.incident import IncidentRead
from app.services.incident_service import IncidentService

router = APIRouter(
    prefix="/incidents",
    tags=["Incidents"],
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)


@router.get("", response_model=Page[IncidentRead], summary="Incident history")
def list_incidents(
    user: CurrentUser,
    db: DbSession,
    paging: Pagination,
    window: OptionalRange,
    status: Annotated[Literal["open", "resolved"] | None, Query()] = None,
    endpoint_id: Annotated[int | None, Query(ge=1, le=2_147_483_647)] = None,
    sort_by: Annotated[Literal["started_at", "resolved_at", "failed_checks"], Query()] = "started_at",
    order: SortOrder = "desc",
) -> Page[IncidentRead]:
    return IncidentService(db).list_page(
        user.id,
        status=status,
        endpoint_id=endpoint_id,
        date_from=window.date_from,
        date_to=window.date_to,
        sort_by=sort_by,
        order=order,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.get("/{incident_id}", response_model=IncidentRead, summary="Incident details")
def get_incident(incident_id: ResourceId, user: CurrentUser, db: DbSession) -> IncidentRead:
    return IncidentService(db).get(user.id, incident_id)
