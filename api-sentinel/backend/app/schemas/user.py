from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.schemas.common import Email


def _validate_password(value: str) -> str:
    if not (re.search(r"[A-Za-z]", value) and re.search(r"\d", value)):
        raise ValueError("Password must contain at least one letter and one digit")
    return value


Password = Annotated[str, Field(min_length=8, max_length=128), AfterValidator(_validate_password)]


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str | None
    is_active: bool
    alert_email: str | None
    email_alerts_enabled: bool
    created_at: datetime


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None
    alert_email: Email | None = None
    email_alerts_enabled: bool | None = None

    @field_validator("alert_email", mode="before")
    @classmethod
    def _blank_alert_email_clears(cls, value: object) -> object:
        # An empty string means "use my account email".
        if isinstance(value, str) and not value.strip():
            return None
        return value


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=128)
    new_password: Password
