from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.core.config import get_settings
from app.core.enums import BODY_METHODS, HttpMethod
from app.utils import ssrf
from app.utils.headers import validate_headers
from app.utils.status_codes import normalize_status_spec

MAX_BODY_BYTES = 64 * 1024
MAX_TAGS = 10
_TAG_RE = r"^[a-z0-9][a-z0-9._-]{0,31}$"

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class _EndpointValidators(BaseModel):
    """Field validators shared by the create and update schemas (None-safe)."""

    @field_validator("url", check_fields=False)
    @classmethod
    def _check_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            ssrf.parse_url(value)  # syntax + literal-IP/hostname checks; DNS happens in the service
        except ssrf.TargetBlockedError as exc:
            raise ValueError(str(exc)) from exc
        return value.strip()

    @field_validator("interval_seconds", check_fields=False)
    @classmethod
    def _check_interval(cls, value: int | None) -> int | None:
        if value is None:
            return None
        s = get_settings()
        if not s.min_interval_seconds <= value <= s.max_interval_seconds:
            raise ValueError(
                f"Interval must be between {s.min_interval_seconds} and {s.max_interval_seconds} seconds"
            )
        return value

    @field_validator("timeout_seconds", check_fields=False)
    @classmethod
    def _check_timeout(cls, value: int | None) -> int | None:
        if value is None:
            return None
        s = get_settings()
        if not s.min_timeout_seconds <= value <= s.max_timeout_seconds:
            raise ValueError(
                f"Timeout must be between {s.min_timeout_seconds} and {s.max_timeout_seconds} seconds"
            )
        return value

    @field_validator("expected_status", check_fields=False)
    @classmethod
    def _check_expected_status(cls, value: str | None) -> str | None:
        return None if value is None else normalize_status_spec(value)

    @field_validator("headers", check_fields=False)
    @classmethod
    def _check_headers(cls, value: dict[str, str] | None) -> dict[str, str] | None:
        # Masked placeholders are valid strings here; the service resolves them on update.
        return None if value is None else validate_headers(value)

    @field_validator("request_body", check_fields=False)
    @classmethod
    def _check_body(cls, value: str | None) -> str | None:
        if value is not None and len(value.encode("utf-8")) > MAX_BODY_BYTES:
            raise ValueError(f"Request body must not exceed {MAX_BODY_BYTES // 1024} KB")
        return value or None

    @field_validator("tags", check_fields=False)
    @classmethod
    def _check_tags(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned = sorted({tag.strip().lower() for tag in value if tag.strip()})
        if len(cleaned) > MAX_TAGS:
            raise ValueError(f"At most {MAX_TAGS} tags are allowed")
        for tag in cleaned:
            if not re.match(_TAG_RE, tag):
                raise ValueError(f"Invalid tag {tag!r}: use 1-32 lowercase letters, digits, '.', '_' or '-'")
        return cleaned


class EndpointCreate(_EndpointValidators):
    model_config = ConfigDict(extra="forbid")

    name: Name
    url: str
    method: HttpMethod = HttpMethod.GET
    interval_seconds: int = Field(default_factory=lambda: get_settings().default_interval_seconds)
    timeout_seconds: int = Field(default_factory=lambda: get_settings().default_timeout_seconds)
    expected_status: str = "200-299"
    headers: dict[str, str] = Field(default_factory=dict)
    request_body: str | None = None
    tags: list[str] = Field(default_factory=list)
    failure_threshold: int = Field(
        default_factory=lambda: get_settings().default_failure_threshold, ge=1, le=10
    )

    @model_validator(mode="after")
    def _cross_field_rules(self) -> EndpointCreate:
        check_cross_field_rules(self.method, self.timeout_seconds, self.interval_seconds, self.request_body)
        return self


class EndpointUpdate(_EndpointValidators):
    """Partial update (PATCH): only supplied fields change."""

    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    url: str | None = None
    method: HttpMethod | None = None
    interval_seconds: int | None = None
    timeout_seconds: int | None = None
    expected_status: str | None = None
    headers: dict[str, str] | None = None
    request_body: str | None = None
    tags: list[str] | None = None
    failure_threshold: int | None = Field(default=None, ge=1, le=10)

    @model_validator(mode="after")
    def _non_null_required_fields(self) -> EndpointUpdate:
        for field in (
            "name",
            "url",
            "method",
            "interval_seconds",
            "timeout_seconds",
            "expected_status",
            "failure_threshold",
        ):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


def check_cross_field_rules(
    method: str, timeout_seconds: int, interval_seconds: int, request_body: str | None
) -> None:
    """Rules involving several fields; raised as ``ValueError`` (caught by Pydantic/services)."""
    if timeout_seconds >= interval_seconds:
        raise ValueError("Timeout must be shorter than the monitoring interval")
    if request_body and HttpMethod(method) not in BODY_METHODS:
        raise ValueError(f"A request body is not supported for {method} requests")


class EndpointRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    url: str
    method: str
    interval_seconds: int
    timeout_seconds: int
    expected_status: str
    headers: dict[str, str]  # sensitive values are masked
    request_body: str | None
    tags: list[str]
    failure_threshold: int
    is_paused: bool
    status: str  # up | down | unknown | paused
    consecutive_failures: int
    last_checked_at: datetime | None
    next_check_at: datetime | None
    last_status_code: int | None
    last_response_time_ms: float | None
    created_at: datetime
    updated_at: datetime
