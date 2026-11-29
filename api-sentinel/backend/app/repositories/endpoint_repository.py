from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import EndpointTag, MonitoredEndpoint
from app.repositories.base import escape_like, order_by_clause, paginate_scalars

SORT_COLUMNS = {
    "name": MonitoredEndpoint.name,
    "created_at": MonitoredEndpoint.created_at,
    "last_checked_at": MonitoredEndpoint.last_checked_at,
    "response_time": MonitoredEndpoint.last_response_time_ms,
    "status": MonitoredEndpoint.current_status,
}


class EndpointRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, endpoint_id: int, *, for_update: bool = False) -> MonitoredEndpoint | None:
        stmt = select(MonitoredEndpoint).where(MonitoredEndpoint.id == endpoint_id)
        if for_update:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_for_user(self, user_id: int, endpoint_id: int) -> MonitoredEndpoint | None:
        """Fetch an endpoint only if it belongs to ``user_id`` (data isolation)."""
        stmt = select(MonitoredEndpoint).where(
            MonitoredEndpoint.id == endpoint_id, MonitoredEndpoint.user_id == user_id
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def name_exists(self, user_id: int, name: str, *, exclude_id: int | None = None) -> bool:
        stmt = select(func.count()).where(
            MonitoredEndpoint.user_id == user_id, func.lower(MonitoredEndpoint.name) == name.lower()
        )
        if exclude_id is not None:
            stmt = stmt.where(MonitoredEndpoint.id != exclude_id)
        return self.db.execute(stmt).scalar_one() > 0

    def add(self, endpoint: MonitoredEndpoint) -> MonitoredEndpoint:
        self.db.add(endpoint)
        self.db.flush()
        return endpoint

    def delete(self, endpoint: MonitoredEndpoint) -> None:
        self.db.delete(endpoint)

    def list_for_user(
        self,
        user_id: int,
        *,
        search: str | None,
        status: str | None,
        method: str | None,
        tag: str | None,
        sort_by: str,
        order: str,
        page: int,
        page_size: int,
    ) -> tuple[list[MonitoredEndpoint], int]:
        stmt = select(MonitoredEndpoint).where(MonitoredEndpoint.user_id == user_id)
        if search:
            pattern = f"%{escape_like(search.strip())}%"
            stmt = stmt.where(
                or_(
                    MonitoredEndpoint.name.ilike(pattern, escape="\\"),
                    MonitoredEndpoint.url.ilike(pattern, escape="\\"),
                )
            )
        if status == "paused":
            stmt = stmt.where(MonitoredEndpoint.is_paused.is_(True))
        elif status in {"up", "down", "unknown"}:
            stmt = stmt.where(
                MonitoredEndpoint.is_paused.is_(False), MonitoredEndpoint.current_status == status
            )
        if method:
            stmt = stmt.where(MonitoredEndpoint.method == method.upper())
        if tag:
            tagged = select(EndpointTag.endpoint_id).where(EndpointTag.tag == tag.strip().lower())
            stmt = stmt.where(MonitoredEndpoint.id.in_(tagged))

        column = SORT_COLUMNS.get(sort_by, MonitoredEndpoint.created_at)
        stmt = stmt.order_by(order_by_clause(column, order), MonitoredEndpoint.id)
        return paginate_scalars(self.db, stmt, page, page_size)

    def list_all_for_user(self, user_id: int) -> list[MonitoredEndpoint]:
        stmt = (
            select(MonitoredEndpoint)
            .where(MonitoredEndpoint.user_id == user_id)
            .order_by(MonitoredEndpoint.name)
        )
        return list(self.db.execute(stmt).scalars().all())

    def list_due(self, now: datetime, limit: int) -> list[tuple[int, int]]:
        """Return ``(id, interval_seconds)`` of active endpoints whose check is due."""
        stmt = (
            select(MonitoredEndpoint.id, MonitoredEndpoint.interval_seconds)
            .where(
                MonitoredEndpoint.is_paused.is_(False),
                or_(MonitoredEndpoint.next_check_at.is_(None), MonitoredEndpoint.next_check_at <= now),
            )
            .order_by(MonitoredEndpoint.next_check_at)
            .limit(limit)
        )
        return [(row[0], row[1]) for row in self.db.execute(stmt).all()]
