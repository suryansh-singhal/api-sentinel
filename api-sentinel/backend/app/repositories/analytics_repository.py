"""Aggregate queries for the analytics dashboard.

All aggregation happens inside the database so the cost does not grow with the
number of stored check results. Time bucketing is dialect specific (PostgreSQL in
production, SQLite in tests).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import Integer, case, cast, extract, func, literal_column, select
from sqlalchemy.orm import Session

from app.models import CheckResult, Incident, MonitoredEndpoint


@dataclass(frozen=True)
class CheckAggregate:
    checks: int
    successes: int
    avg_response_time_ms: float | None


@dataclass(frozen=True)
class BucketRow:
    timestamp: datetime
    checks: int
    successes: int
    avg_response_time_ms: float | None


@dataclass(frozen=True)
class EndpointAggregateRow:
    endpoint: MonitoredEndpoint
    checks: int
    successes: int
    avg_response_time_ms: float | None


def _success_count():  # type: ignore[no-untyped-def]
    return func.coalesce(func.sum(case((CheckResult.success.is_(True), 1), else_=0)), 0)


def _avg_response_time():  # type: ignore[no-untyped-def]
    # Only checks that actually received an HTTP response have a meaningful latency.
    return func.avg(case((CheckResult.status_code.isnot(None), CheckResult.response_time_ms)))


class AnalyticsRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # -- helpers ---------------------------------------------------------------
    def _bucket_expression(self, bucket_seconds: int):  # type: ignore[no-untyped-def]
        size = literal_column(str(int(bucket_seconds)))  # validated int, inlined on purpose
        dialect = self.db.get_bind().dialect.name
        if dialect == "postgresql":
            return func.floor(extract("epoch", CheckResult.checked_at) / size)
        return cast(func.strftime("%s", CheckResult.checked_at), Integer) / size

    # -- endpoint level counters -------------------------------------------------
    def endpoint_status_counts(self, user_id: int) -> dict[str, int]:
        stmt = select(
            func.count(),
            func.coalesce(func.sum(case((MonitoredEndpoint.is_paused.is_(True), 1), else_=0)), 0),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (MonitoredEndpoint.is_paused.is_(False))
                            & (MonitoredEndpoint.current_status == "up"),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (MonitoredEndpoint.is_paused.is_(False))
                            & (MonitoredEndpoint.current_status == "down"),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (MonitoredEndpoint.is_paused.is_(False))
                            & (MonitoredEndpoint.current_status == "unknown"),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
        ).where(MonitoredEndpoint.user_id == user_id)
        total, paused, healthy, unhealthy, unknown = self.db.execute(stmt).one()
        return {
            "total": int(total),
            "paused": int(paused),
            "healthy": int(healthy),
            "unhealthy": int(unhealthy),
            "unknown": int(unknown),
        }

    # -- check aggregates ----------------------------------------------------------
    def aggregate_for_user(self, user_id: int, start: datetime, end: datetime) -> CheckAggregate:
        stmt = (
            select(func.count(CheckResult.id), _success_count(), _avg_response_time())
            .join(MonitoredEndpoint, MonitoredEndpoint.id == CheckResult.endpoint_id)
            .where(
                MonitoredEndpoint.user_id == user_id,
                CheckResult.checked_at >= start,
                CheckResult.checked_at <= end,
            )
        )
        checks, successes, avg = self.db.execute(stmt).one()
        return CheckAggregate(int(checks), int(successes), float(avg) if avg is not None else None)

    def aggregate_for_endpoint(self, endpoint_id: int, start: datetime, end: datetime):  # type: ignore[no-untyped-def]
        stmt = select(
            func.count(CheckResult.id),
            _success_count(),
            _avg_response_time(),
            func.min(case((CheckResult.status_code.isnot(None), CheckResult.response_time_ms))),
            func.max(case((CheckResult.status_code.isnot(None), CheckResult.response_time_ms))),
        ).where(
            CheckResult.endpoint_id == endpoint_id,
            CheckResult.checked_at >= start,
            CheckResult.checked_at <= end,
        )
        return self.db.execute(stmt).one()

    def response_times(
        self, endpoint_id: int, start: datetime, end: datetime, limit: int = 50_000
    ) -> list[float]:
        stmt = (
            select(CheckResult.response_time_ms)
            .where(
                CheckResult.endpoint_id == endpoint_id,
                CheckResult.status_code.isnot(None),
                CheckResult.response_time_ms.isnot(None),
                CheckResult.checked_at >= start,
                CheckResult.checked_at <= end,
            )
            .order_by(CheckResult.response_time_ms)
            .limit(limit)
        )
        return [float(v) for v in self.db.execute(stmt).scalars().all()]

    def timeseries(
        self,
        user_id: int,
        start: datetime,
        end: datetime,
        bucket_seconds: int,
        endpoint_id: int | None = None,
    ) -> list[BucketRow]:
        bucket = self._bucket_expression(bucket_seconds).label("bucket")
        stmt = (
            select(bucket, func.count(CheckResult.id), _success_count(), _avg_response_time())
            .join(MonitoredEndpoint, MonitoredEndpoint.id == CheckResult.endpoint_id)
            .where(
                MonitoredEndpoint.user_id == user_id,
                CheckResult.checked_at >= start,
                CheckResult.checked_at <= end,
            )
            .group_by(bucket)
            .order_by(bucket)
        )
        if endpoint_id is not None:
            stmt = stmt.where(CheckResult.endpoint_id == endpoint_id)
        rows = []
        for bucket_index, checks, successes, avg in self.db.execute(stmt).all():
            rows.append(
                BucketRow(
                    timestamp=datetime.fromtimestamp(int(bucket_index) * bucket_seconds, tz=UTC),
                    checks=int(checks),
                    successes=int(successes),
                    avg_response_time_ms=float(avg) if avg is not None else None,
                )
            )
        return rows

    def endpoint_overview(self, user_id: int, start: datetime, end: datetime) -> list[EndpointAggregateRow]:
        agg = (
            select(
                CheckResult.endpoint_id.label("eid"),
                func.count(CheckResult.id).label("checks"),
                _success_count().label("successes"),
                _avg_response_time().label("avg_rt"),
            )
            .where(CheckResult.checked_at >= start, CheckResult.checked_at <= end)
            .group_by(CheckResult.endpoint_id)
            .subquery()
        )
        stmt = (
            select(MonitoredEndpoint, agg.c.checks, agg.c.successes, agg.c.avg_rt)
            .outerjoin(agg, agg.c.eid == MonitoredEndpoint.id)
            .where(MonitoredEndpoint.user_id == user_id)
            .order_by(MonitoredEndpoint.name)
        )
        return [
            EndpointAggregateRow(
                endpoint=ep,
                checks=int(checks or 0),
                successes=int(successes or 0),
                avg_response_time_ms=float(avg) if avg is not None else None,
            )
            for ep, checks, successes, avg in self.db.execute(stmt).all()
        ]

    # -- incidents -----------------------------------------------------------------
    def incident_counts(self, user_id: int, start: datetime, end: datetime) -> tuple[int, int]:
        """Return ``(open_incidents_now, incidents_started_in_range)``."""
        base = select(func.count(Incident.id)).join(
            MonitoredEndpoint, MonitoredEndpoint.id == Incident.endpoint_id
        )
        open_now = self.db.execute(
            base.where(MonitoredEndpoint.user_id == user_id, Incident.status == "open")
        ).scalar_one()
        in_range = self.db.execute(
            base.where(
                MonitoredEndpoint.user_id == user_id,
                Incident.started_at >= start,
                Incident.started_at <= end,
            )
        ).scalar_one()
        return int(open_now), int(in_range)

    def incident_count_for_endpoint(self, endpoint_id: int, start: datetime, end: datetime) -> int:
        stmt = select(func.count(Incident.id)).where(
            Incident.endpoint_id == endpoint_id,
            Incident.started_at >= start,
            Incident.started_at <= end,
        )
        return int(self.db.execute(stmt).scalar_one())
