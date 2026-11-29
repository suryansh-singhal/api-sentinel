from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class IncidentRead(BaseModel):
    id: int
    endpoint_id: int
    endpoint_name: str
    endpoint_url: str
    status: str
    started_at: datetime
    resolved_at: datetime | None
    duration_seconds: int
    failure_reason: str | None
    error_type: str | None
    last_status_code: int | None
    failed_checks: int
