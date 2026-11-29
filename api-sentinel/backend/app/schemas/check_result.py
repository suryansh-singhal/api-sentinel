from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CheckResultRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    endpoint_id: int
    checked_at: datetime
    success: bool
    status_code: int | None
    response_time_ms: float | None
    error_type: str | None
    error_message: str | None
