from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class SummaryRead(BaseModel):
    range_start: datetime
    range_end: datetime
    total_endpoints: int
    healthy_endpoints: int
    unhealthy_endpoints: int
    paused_endpoints: int
    unknown_endpoints: int
    uptime_percentage: float | None
    average_response_time_ms: float | None
    total_checks: int
    failed_checks: int
    open_incidents: int
    incidents_in_range: int


class TimeseriesPoint(BaseModel):
    timestamp: datetime
    checks: int
    failures: int
    uptime_percentage: float
    avg_response_time_ms: float | None


class TimeseriesRead(BaseModel):
    range_start: datetime
    range_end: datetime
    bucket_seconds: int
    points: list[TimeseriesPoint]


class EndpointOverviewItem(BaseModel):
    id: int
    name: str
    url: str
    method: str
    status: str
    is_paused: bool
    uptime_percentage: float | None
    avg_response_time_ms: float | None
    checks: int
    last_checked_at: datetime | None
    last_status_code: int | None
    last_response_time_ms: float | None


class EndpointStatsRead(BaseModel):
    endpoint_id: int
    range_start: datetime
    range_end: datetime
    total_checks: int
    failed_checks: int
    uptime_percentage: float | None
    avg_response_time_ms: float | None
    min_response_time_ms: float | None
    max_response_time_ms: float | None
    p95_response_time_ms: float | None
    incidents: int
