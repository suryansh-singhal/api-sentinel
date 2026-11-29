from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models import Incident
from app.repositories.incident_repository import IncidentRepository
from app.schemas.common import Page
from app.schemas.incident import IncidentRead
from app.utils.time import utcnow


def to_incident_read(incident: Incident, endpoint_name: str, endpoint_url: str) -> IncidentRead:
    return IncidentRead(
        id=incident.id,
        endpoint_id=incident.endpoint_id,
        endpoint_name=endpoint_name,
        endpoint_url=endpoint_url,
        status=incident.status,
        started_at=incident.started_at,
        resolved_at=incident.resolved_at,
        duration_seconds=incident.duration_seconds(utcnow()),
        failure_reason=incident.failure_reason,
        error_type=incident.error_type,
        last_status_code=incident.last_status_code,
        failed_checks=incident.failed_checks,
    )


class IncidentService:
    def __init__(self, db: Session) -> None:
        self.incidents = IncidentRepository(db)

    def list_page(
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
    ) -> Page[IncidentRead]:
        rows, total = self.incidents.list_for_user(
            user_id,
            status=status,
            endpoint_id=endpoint_id,
            date_from=date_from,
            date_to=date_to,
            sort_by=sort_by,
            order=order,
            page=page,
            page_size=page_size,
        )
        items = [to_incident_read(incident, name, url) for incident, name, url in rows]
        return Page.build(items, total, page, page_size)

    def get(self, user_id: int, incident_id: int) -> IncidentRead:
        row = self.incidents.get_for_user(user_id, incident_id)
        if row is None:
            raise NotFoundError("Incident not found")
        incident, name, url = row
        return to_incident_read(incident, name, url)
