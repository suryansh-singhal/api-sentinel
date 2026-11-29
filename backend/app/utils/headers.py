"""Validation and masking of user supplied HTTP request headers."""

from __future__ import annotations

import re

MASK = "********"
MAX_HEADERS = 20
MAX_NAME_LENGTH = 64
MAX_VALUE_LENGTH = 2048

_TOKEN = re.compile(r"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$")
_SENSITIVE = re.compile(
    r"(authorization|cookie|token|secret|key|password|passwd|credential|auth|signature|session)",
    re.IGNORECASE,
)

# Headers controlled by the HTTP client / connection layer. Allowing users to set
# them enables request smuggling and Host-header tricks, so they are rejected.
FORBIDDEN_HEADERS = frozenset(
    {
        "host",
        "content-length",
        "connection",
        "keep-alive",
        "transfer-encoding",
        "upgrade",
        "te",
        "trailer",
        "expect",
        "proxy-authorization",
        "proxy-connection",
    }
)


def is_sensitive_header(name: str) -> bool:
    return bool(_SENSITIVE.search(name))


def validate_headers(headers: dict[str, str]) -> dict[str, str]:
    """Validate and return a clean copy of ``headers`` or raise ``ValueError``."""
    if len(headers) > MAX_HEADERS:
        raise ValueError(f"At most {MAX_HEADERS} headers are allowed")

    cleaned: dict[str, str] = {}
    seen: set[str] = set()
    for raw_name, raw_value in headers.items():
        name = raw_name.strip()
        value = raw_value.strip() if isinstance(raw_value, str) else raw_value
        if not name or len(name) > MAX_NAME_LENGTH or not _TOKEN.match(name):
            raise ValueError(f"Invalid header name: {raw_name!r}")
        lowered = name.lower()
        if lowered in FORBIDDEN_HEADERS:
            raise ValueError(f"Header {name!r} cannot be set")
        if lowered in seen:
            raise ValueError(f"Duplicate header: {name!r}")
        if not isinstance(value, str) or len(value) > MAX_VALUE_LENGTH:
            raise ValueError(f"Header {name!r} value is invalid or too long")
        if not value.isascii() or any(ord(ch) < 32 and ch != "\t" for ch in value) or "\x7f" in value:
            raise ValueError(f"Header {name!r} contains invalid characters")
        seen.add(lowered)
        cleaned[name] = value
    return cleaned


def mask_headers(headers: dict[str, str]) -> dict[str, str]:
    """Replace values of sensitive headers with a fixed placeholder."""
    return {k: (MASK if is_sensitive_header(k) else v) for k, v in headers.items()}
