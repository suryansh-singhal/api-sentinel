"""String enumerations used by the domain model (stored as VARCHAR + CHECK)."""

from __future__ import annotations

from enum import StrEnum


class HttpMethod(StrEnum):
    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    PATCH = "PATCH"
    DELETE = "DELETE"
    HEAD = "HEAD"
    OPTIONS = "OPTIONS"


BODY_METHODS = frozenset({HttpMethod.POST, HttpMethod.PUT, HttpMethod.PATCH, HttpMethod.DELETE})


class EndpointStatus(StrEnum):
    """Result of the most recent check. ``paused`` is derived from ``is_paused``."""

    UNKNOWN = "unknown"
    UP = "up"
    DOWN = "down"
    PAUSED = "paused"


class IncidentStatus(StrEnum):
    OPEN = "open"
    RESOLVED = "resolved"


class NotificationEvent(StrEnum):
    INCIDENT_OPENED = "incident_opened"
    INCIDENT_RESOLVED = "incident_resolved"
    TEST = "test"


class NotificationStatus(StrEnum):
    SENT = "sent"
    FAILED = "failed"
    SKIPPED = "skipped"


class CheckErrorType(StrEnum):
    TIMEOUT = "timeout"
    DNS_ERROR = "dns_error"
    CONNECTION_ERROR = "connection_error"
    SSL_ERROR = "ssl_error"
    BLOCKED_TARGET = "blocked_target"
    UNEXPECTED_STATUS = "unexpected_status"
    REQUEST_ERROR = "request_error"
