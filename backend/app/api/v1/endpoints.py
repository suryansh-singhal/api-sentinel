from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request, Response

from app.api.deps import (
    CheckDispatcherDep,
    CurrentUser,
    DbSession,
    EndpointServiceDep,
    OptionalRange,
    Pagination,
    Range,
    ResourceId,
    SortOrder,
)
from app.core.config import get_settings
from app.core.enums import HttpMethod
from app.core.rate_limit import enforce_rate_limit
from app.schemas.analytics import EndpointStatsRead
from app.schemas.check_result import CheckResultRead
from app.schemas.common import ErrorResponse, Message, Page
from app.schemas.endpoint import EndpointCreate, EndpointRead, EndpointUpdate
from app.services.analytics_service import AnalyticsService
from app.services.result_service import ResultService

router = APIRouter(
    prefix="/endpoints",
    tags=["Endpoints"],
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)


@router.get("", response_model=Page[EndpointRead], summary="List monitored endpoints")
def list_endpoints(
    user: CurrentUser,
    service: EndpointServiceDep,
    paging: Pagination,
    search: Annotated[str | None, Query(max_length=100, description="Match name or URL")] = None,
    status: Annotated[Literal["up", "down", "unknown", "paused"] | None, Query()] = None,
    method: Annotated[HttpMethod | None, Query()] = None,
    tag: Annotated[str | None, Query(max_length=32)] = None,
    sort_by: Annotated[
        Literal["name", "created_at", "last_checked_at", "response_time", "status"], Query()
    ] = "created_at",
    order: SortOrder = "desc",
) -> Page[EndpointRead]:
    return service.list_page(
        user,
        search=search,
        status=status,
        method=method.value if method else None,
        tag=tag,
        sort_by=sort_by,
        order=order,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.post(
    "",
    response_model=EndpointRead,
    status_code=201,
    responses={409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Add an endpoint to monitor",
)
def create_endpoint(body: EndpointCreate, user: CurrentUser, service: EndpointServiceDep) -> EndpointRead:
    return service.create(user, body)


@router.get("/{endpoint_id}", response_model=EndpointRead, summary="Endpoint details")
def get_endpoint(endpoint_id: ResourceId, user: CurrentUser, service: EndpointServiceDep) -> EndpointRead:
    return service.get(user, endpoint_id)


@router.patch(
    "/{endpoint_id}",
    response_model=EndpointRead,
    responses={409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Edit an endpoint (partial update)",
)
def update_endpoint(
    endpoint_id: ResourceId, body: EndpointUpdate, user: CurrentUser, service: EndpointServiceDep
) -> EndpointRead:
    return service.update(user, endpoint_id, body)


@router.delete("/{endpoint_id}", status_code=204, summary="Delete an endpoint and its history")
def delete_endpoint(endpoint_id: ResourceId, user: CurrentUser, service: EndpointServiceDep) -> Response:
    service.delete(user, endpoint_id)
    return Response(status_code=204)


@router.post("/{endpoint_id}/pause", response_model=EndpointRead, summary="Pause monitoring")
def pause_endpoint(endpoint_id: ResourceId, user: CurrentUser, service: EndpointServiceDep) -> EndpointRead:
    return service.set_paused(user, endpoint_id, True)


@router.post("/{endpoint_id}/resume", response_model=EndpointRead, summary="Resume monitoring")
def resume_endpoint(endpoint_id: ResourceId, user: CurrentUser, service: EndpointServiceDep) -> EndpointRead:
    return service.set_paused(user, endpoint_id, False)


@router.post(
    "/{endpoint_id}/check",
    response_model=Message,
    status_code=202,
    responses={409: {"model": ErrorResponse}, 429: {"model": ErrorResponse}},
    summary="Queue an immediate check",
)
def check_now(
    endpoint_id: ResourceId,
    user: CurrentUser,
    service: EndpointServiceDep,
    dispatcher: CheckDispatcherDep,
    request: Request,
) -> Message:
    enforce_rate_limit("manual_check", f"user:{user.id}", get_settings().rate_limit_manual_check_per_minute)
    service.request_check(user, endpoint_id, dispatcher)
    return Message(message="Check queued")


@router.get(
    "/{endpoint_id}/results",
    response_model=Page[CheckResultRead],
    summary="Monitoring history (paginated, filterable)",
)
def list_results(
    endpoint_id: ResourceId,
    user: CurrentUser,
    db: DbSession,
    paging: Pagination,
    window: OptionalRange,
    success: Annotated[bool | None, Query()] = None,
    status_code: Annotated[int | None, Query(ge=100, le=599)] = None,
    sort_by: Annotated[Literal["checked_at", "response_time_ms", "status_code"], Query()] = "checked_at",
    order: SortOrder = "desc",
) -> Page[CheckResultRead]:
    return ResultService(db).list_page(
        user.id,
        endpoint_id,
        success=success,
        status_code=status_code,
        date_from=window.date_from,
        date_to=window.date_to,
        sort_by=sort_by,
        order=order,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.get("/{endpoint_id}/stats", response_model=EndpointStatsRead, summary="Uptime & latency statistics")
def endpoint_stats(
    endpoint_id: ResourceId, user: CurrentUser, db: DbSession, window: Range
) -> EndpointStatsRead:
    return AnalyticsService(db).endpoint_stats(user.id, endpoint_id, window.start, window.end)
