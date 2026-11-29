"""JWT access token creation and validation."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import jwt

from app.core.config import get_settings
from app.utils.time import utcnow


class TokenError(Exception):
    """The supplied token is missing claims, expired, or otherwise invalid."""


def create_access_token(subject: int | str, expires_delta: timedelta | None = None) -> str:
    settings = get_settings()
    now = utcnow()
    expires = now + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    payload: dict[str, Any] = {"sub": str(subject), "iat": now, "exp": expires, "typ": "access"}
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.jwt_algorithm],  # pin the algorithm: never trust the header
            options={"require": ["exp", "iat", "sub"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenError("Token has expired") from exc
    except jwt.InvalidTokenError as exc:
        raise TokenError("Invalid token") from exc
    if payload.get("typ") != "access":
        raise TokenError("Invalid token type")
    return payload
