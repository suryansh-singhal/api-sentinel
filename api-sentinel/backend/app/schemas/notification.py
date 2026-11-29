from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class NotificationLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    endpoint_id: int | None
    incident_id: int | None
    endpoint_name: str | None
    event: str
    recipient: str | None
    status: str
    error: str | None
    created_at: datetime


class NotificationStatusRead(BaseModel):
    smtp_configured: bool
    recipient: str


class TestNotificationResult(BaseModel):
    status: str
    detail: str | None = None
