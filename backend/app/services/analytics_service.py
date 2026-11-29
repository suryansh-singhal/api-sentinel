from __future__ import annotations

import math
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.repositories.analytics_repository import AnalyticsRepository
from app.repositories.endpoint_repository import EndpointRepository
from app.schemas.analytics import (
    EndpointOverviewItem,
    EndpointStatsRead,
    SummaryRead,
    TimeseriesPoint,
    TimeseriesRead,
)

BUCKET_SIZES = (60, 300, 900, 1800, 3600, 10_800, 21_600, 86_400)
TARGET_POINTS = 150


def choose_bucket_seconds(range_seconds: float) -> int:
    """Smallest bucket that keeps the chart at or below ~150 points."""
    for size in BUCKET_SIZES:
        if range_seconds / size <= TARGET_POINTS:
            return size
    return BUCKET_SIZES[-1]


def uptime_percentage(checks: int, successes: int) -> float | None:
    return round(successes / checks * 100, 2) if checks else None


def percentile(sorted_values: list[float], pct: float) -> float | None:
    """Nearest-rank percentile of an already sorted list."""
    if not sorted_values:
        return None
    rank = max(1, math.ceil(pct / 100 * len(sorted_values)))
    return sorted_values[min(rank, len(sorted_values)) - 1]


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 2)


class AnalyticsService:
    def __init__(self, db: Session) -> None:
        self.repo = AnalyticsRepository(db)
        self.endpoints = EndpointRepository(db)

    def summary(self, user_id: int, start: datetime, end: datetime) -> SummaryRead:
        counts = self.repo.endpoint_status_counts(user_id)
        agg = self.repo.aggregate_for_user(user_id, start, end)
        open_incidents, incidents_in_range = self.repo.incident_counts(user_id, start, end)
        return SummaryRead(
            range_start=start,
            range_end=end,
            total_endpoints=counts["total"],
            healthy_endpoints=counts["healthy"],
            unhealthy_endpoints=counts["unhealthy"],
            paused_endpoints=counts["paused"],
            unknown_endpoints=counts["unknown"],
            uptime_percentage=uptime_percentage(agg.checks, agg.successes),
            average_response_time_ms=_round(agg.avg_response_time_ms),
            total_checks=agg.checks,
            failed_checks=agg.checks - agg.successes,
            open_incidents=open_incidents,
            incidents_in_range=incidents_in_range,
        )

    def timeseries(
        self, user_id: int, start: datetime, end: datetime, endpoint_id: int | None
    ) -> TimeseriesRead:
        if endpoint_id is not None and self.endpoints.get_for_user(user_id, endpoint_id) is None:
            raise NotFoundError("Endpoint not found")
        bucket_seconds = choose_bucket_seconds((end - start).total_seconds())
        rows = self.repo.timeseries(user_id, start, end, bucket_seconds, endpoint_id)
        points = [
            TimeseriesPoint(
                timestamp=row.timestamp,
                checks=row.checks,
                failures=row.checks - row.successes,
                uptime_percentage=uptime_percentage(row.checks, row.successes) or 0.0,
                avg_response_time_ms=_round(row.avg_response_time_ms),
            )
            for row in rows
        ]
        return TimeseriesRead(range_start=start, range_end=end, bucket_seconds=bucket_seconds, points=points)

    def overview(self, user_id: int, start: datetime, end: datetime) -> list[EndpointOverviewItem]:
        return [
            EndpointOverviewItem(
                id=row.endpoint.id,
                name=row.endpoint.name,
                url=row.endpoint.url,
                method=row.endpoint.method,
                status=row.endpoint.display_status,
                is_paused=row.endpoint.is_paused,
                uptime_percentage=uptime_percentage(row.checks, row.successes),
                avg_response_time_ms=_round(row.avg_response_time_ms),
                checks=row.checks,
                last_checked_at=row.endpoint.last_checked_at,
                last_status_code=row.endpoint.last_status_code,
                last_response_time_ms=row.endpoint.last_response_time_ms,
            )
            for row in self.repo.endpoint_overview(user_id, start, end)
        ]

    def endpoint_stats(
        self, user_id: int, endpoint_id: int, start: datetime, end: datetime
    ) -> EndpointStatsRead:
        if self.endpoints.get_for_user(user_id, endpoint_id) is None:
            raise NotFoundError("Endpoint not found")
        checks, successes, avg, minimum, maximum = self.repo.aggregate_for_endpoint(endpoint_id, start, end)
        checks, successes = int(checks), int(successes)
        times = self.repo.response_times(endpoint_id, start, end)
        return EndpointStatsRead(
            endpoint_id=endpoint_id,
            range_start=start,
            range_end=end,
            total_checks=checks,
            failed_checks=checks - successes,
            uptime_percentage=uptime_percentage(checks, successes),
            avg_response_time_ms=_round(float(avg) if avg is not None else None),
            min_response_time_ms=_round(float(minimum) if minimum is not None else None),
            max_response_time_ms=_round(float(maximum) if maximum is not None else None),
            p95_response_time_ms=_round(percentile(times, 95)),
            incidents=self.repo.incident_count_for_endpoint(endpoint_id, start, end),
        )
