"""Reusable FastAPI dependencies (auth, pagination, date ranges, service wiring)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import Depends, Path, Query
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AuthenticationError, DomainValidationError
from app.core.tokens import TokenError, decode_access_token
from app.models import User
from app.services.endpoint_service import CheckDispatcher, EndpointService
from app.utils.time import ensure_utc, utcnow

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token", auto_error=False)

DbSession = Annotated[Session, Depends(get_db)]
SortOrder = Literal["asc", "desc"]
ResourceId = Annotated[int, Path(ge=1, le=2_147_483_647)]
MAX_RANGE = timedelta(days=90)
RANGE_PRESETS = {
    "1h": timedelta(hours=1),
    "6h": timedelta(hours=6),
    "24h": timedelta(hours=24),
    "7d": timedelta(days=7),
    "30d": timedelta(days=30),
    "90d": timedelta(days=90),
}


def get_current_user(db: DbSession, token: Annotated[str | None, Depends(oauth2_scheme)]) -> User:
    if not token:
        raise AuthenticationError("Not authenticated")
    try:
        payload = decode_access_token(token)
        user_id = int(payload["sub"])
    except (TokenError, ValueError) as exc:
        raise AuthenticationError("Invalid or expired token") from exc
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("Invalid or expired token")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


@dataclass(frozen=True)
class PageParams:
    page: int
    page_size: int


def pagination(
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PageParams:
    return PageParams(page=page, page_size=page_size)


Pagination = Annotated[PageParams, Depends(pagination)]


@dataclass(frozen=True)
class DateRange:
    start: datetime
    end: datetime


def date_range(
    preset: Annotated[
        Literal["1h", "6h", "24h", "7d", "30d", "90d"], Query(alias="range", description="Preset window")
    ] = "24h",
    date_from: Annotated[datetime | None, Query(description="Overrides the preset (ISO 8601)")] = None,
    date_to: Annotated[datetime | None, Query()] = None,
) -> DateRange:
    end = ensure_utc(date_to) if date_to else utcnow()
    start = ensure_utc(date_from) if date_from else end - RANGE_PRESETS[preset]
    if start >= end:
        raise DomainValidationError.for_field("date_from", "date_from must be earlier than date_to")
    if end - start > MAX_RANGE:
        raise DomainValidationError.for_field("date_from", "Date range must not exceed 90 days")
    return DateRange(start=start, end=end)


Range = Annotated[DateRange, Depends(date_range)]


@dataclass(frozen=True)
class OptionalDateRange:
    date_from: datetime | None
    date_to: datetime | None


def optional_date_range(
    date_from: Annotated[datetime | None, Query()] = None,
    date_to: Annotated[datetime | None, Query()] = None,
) -> OptionalDateRange:
    start = ensure_utc(date_from) if date_from else None
    end = ensure_utc(date_to) if date_to else None
    if start and end and start >= end:
        raise DomainValidationError.for_field("date_from", "date_from must be earlier than date_to")
    return OptionalDateRange(start, end)


OptionalRange = Annotated[OptionalDateRange, Depends(optional_date_range)]


def get_endpoint_service(db: DbSession) -> EndpointService:
    return EndpointService(db)


def get_check_dispatcher() -> CheckDispatcher:
    from app.workers.dispatch import CeleryCheckDispatcher  # lazy: keeps the API importable without Celery

    return CeleryCheckDispatcher()


EndpointServiceDep = Annotated[EndpointService, Depends(get_endpoint_service)]
CheckDispatcherDep = Annotated[CheckDispatcher, Depends(get_check_dispatcher)]
