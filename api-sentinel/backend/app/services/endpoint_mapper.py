"""Conversion between ``MonitoredEndpoint`` rows, API schemas and check targets."""

from __future__ import annotations

import json
import logging

from app.models import MonitoredEndpoint
from app.schemas.endpoint import EndpointRead
from app.services.health_checker import CheckTarget
from app.utils.crypto import DecryptionError, SecretBox, get_secret_box
from app.utils.headers import mask_headers

logger = logging.getLogger(__name__)


def encode_headers(headers: dict[str, str], box: SecretBox | None = None) -> str | None:
    if not headers:
        return None
    return (box or get_secret_box()).encrypt(json.dumps(headers))


def decode_headers(endpoint: MonitoredEndpoint, box: SecretBox | None = None) -> dict[str, str]:
    if not endpoint.headers_encrypted:
        return {}
    try:
        data = json.loads((box or get_secret_box()).decrypt(endpoint.headers_encrypted))
    except (DecryptionError, json.JSONDecodeError):
        logger.error("Could not decrypt headers for endpoint %s", endpoint.id)
        return {}
    return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}


def to_read(endpoint: MonitoredEndpoint, box: SecretBox | None = None) -> EndpointRead:
    return EndpointRead(
        id=endpoint.id,
        name=endpoint.name,
        url=endpoint.url,
        method=endpoint.method,
        interval_seconds=endpoint.interval_seconds,
        timeout_seconds=endpoint.timeout_seconds,
        expected_status=endpoint.expected_status,
        headers=mask_headers(decode_headers(endpoint, box)),
        request_body=endpoint.request_body,
        tags=endpoint.tags,
        failure_threshold=endpoint.failure_threshold,
        is_paused=endpoint.is_paused,
        status=endpoint.display_status,
        consecutive_failures=endpoint.consecutive_failures,
        last_checked_at=endpoint.last_checked_at,
        next_check_at=endpoint.next_check_at,
        last_status_code=endpoint.last_status_code,
        last_response_time_ms=endpoint.last_response_time_ms,
        created_at=endpoint.created_at,
        updated_at=endpoint.updated_at,
    )


def to_check_target(endpoint: MonitoredEndpoint, box: SecretBox | None = None) -> CheckTarget:
    return CheckTarget(
        endpoint_id=endpoint.id,
        url=endpoint.url,
        method=endpoint.method,
        timeout_seconds=endpoint.timeout_seconds,
        expected_status=endpoint.expected_status,
        headers=decode_headers(endpoint, box),
        body=endpoint.request_body,
    )
