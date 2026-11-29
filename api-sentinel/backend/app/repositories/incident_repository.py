from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Incident, MonitoredEndpoint
from app.repositories.base import order_by_clause, paginate_rows

SORT_COLUMNS = {
    "started_at": Incident.started_at,
    "resolved_at": Incident.resolved_at,
    "failed_checks": Incident.failed_checks,
}


class IncidentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, incident_id: int) -> Incident | None:
        return self.db.get(Incident, incident_id)

    def get_open_for_endpoint(self, endpoint_id: int) -> Incident | None:
        stmt = select(Incident).where(Incident.endpoint_id == endpoint_id, Incident.status == "open")
        return self.db.execute(stmt).scalar_one_or_none()

    def add(self, incident: Incident) -> Incident:
        self.db.add(incident)
        self.db.flush()
        return incident

    def get_for_user(self, user_id: int, incident_id: int):  # type: ignore[no-untyped-def]
        stmt = (
            select(Incident, MonitoredEndpoint.name, MonitoredEndpoint.url)
            .join(MonitoredEndpoint, MonitoredEndpoint.id == Incident.endpoint_id)
            .where(Incident.id == incident_id, MonitoredEndpoint.user_id == user_id)
        )
        return self.db.execute(stmt).one_or_none()

    def list_for_user(
        self,
        user_id: int,
        *,
        status: str | None,
        endpoint_id: int | None,
        date_from: datetime | None,
        date_to: datetime | None,
        sort_by: str,
        order: str,
        page: int,
        page_size: int,
    ):  # type: ignore[no-untyped-def]
        """Return ``(rows, total)`` where each row is ``(Incident, endpoint_name, endpoint_url)``."""
        stmt = (
            select(Incident, MonitoredEndpoint.name, MonitoredEndpoint.url)
            .join(MonitoredEndpoint, MonitoredEndpoint.id == Incident.endpoint_id)
            .where(MonitoredEndpoint.user_id == user_id)
        )
        if status:
            stmt = stmt.where(Incident.status == status)
        if endpoint_id is not None:
            stmt = stmt.where(Incident.endpoint_id == endpoint_id)
        if date_from is not None:
            stmt = stmt.where(Incident.started_at >= date_from)
        if date_to is not None:
            stmt = stmt.where(Incident.started_at <= date_to)
        column = SORT_COLUMNS.get(sort_by, Incident.started_at)
        stmt = stmt.order_by(order_by_clause(column, order), Incident.id.desc())
        return paginate_rows(self.db, stmt, page, page_size)
