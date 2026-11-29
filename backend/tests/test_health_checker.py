"""HealthChecker behaviour against mocked HTTP transports (no real network, no real DNS)."""

from __future__ import annotations

import socket

import httpx
import pytest

from app.core.config import get_settings
from app.core.enums import CheckErrorType
from app.services.health_checker import CheckTarget, HealthChecker
from tests.conftest import PUBLIC_IP, fake_resolver


def make_checker(handler, resolver=fake_resolver) -> HealthChecker:
    return HealthChecker(transport=httpx.MockTransport(handler), resolver=resolver)


def target(**overrides) -> CheckTarget:
    values = {
        "endpoint_id": 1,
        "url": "https://api.example.test/health",
        "method": "GET",
        "timeout_seconds": 5,
        "expected_status": "200-299",
    }
    values.update(overrides)
    return CheckTarget(**values)


def test_successful_check_records_status_and_latency() -> None:
    outcome = make_checker(lambda request: httpx.Response(200)).check(target())
    assert outcome.success is True
    assert outcome.status_code == 200
    assert outcome.response_time_ms >= 0
    assert outcome.error_type is None and outcome.error_message is None


def test_unexpected_status_is_a_failure_with_reason() -> None:
    outcome = make_checker(lambda request: httpx.Response(503)).check(target())
    assert outcome.success is False
    assert outcome.status_code == 503
    assert outcome.error_type == CheckErrorType.UNEXPECTED_STATUS
    assert "503" in (outcome.error_message or "")


@pytest.mark.parametrize(
    ("expected", "status", "ok"),
    [
        ("200", 200, True),
        ("200", 201, False),
        ("2xx", 204, True),
        ("200,404", 404, True),
        ("200-299", 301, False),
    ],
)
def test_expected_status_matching(expected: str, status: int, ok: bool) -> None:
    outcome = make_checker(lambda request: httpx.Response(status)).check(target(expected_status=expected))
    assert outcome.success is ok


def test_timeout_is_reported() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("too slow", request=request)

    outcome = make_checker(handler).check(target(timeout_seconds=3))
    assert outcome.success is False
    assert outcome.status_code is None
    assert outcome.error_type == CheckErrorType.TIMEOUT
    assert "3s" in (outcome.error_message or "")


def test_connection_error_is_reported() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    outcome = make_checker(handler).check(target())
    assert outcome.success is False
    assert outcome.error_type == CheckErrorType.CONNECTION_ERROR


def test_dns_failure_is_reported() -> None:
    def failing_resolver(host: str, port: int) -> list[str]:
        raise socket.gaierror("Name or service not known")

    outcome = make_checker(lambda r: httpx.Response(200), resolver=failing_resolver).check(target())
    assert outcome.success is False
    assert outcome.error_type == CheckErrorType.DNS_ERROR
    assert outcome.status_code is None


def test_target_resolving_to_private_address_is_blocked_and_never_requested() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200)

    outcome = make_checker(handler).check(target(url="http://rebind.example.test/"))
    assert outcome.success is False
    assert outcome.error_type == CheckErrorType.BLOCKED_TARGET
    assert calls == []


def test_connection_is_pinned_to_validated_ip_and_keeps_host_header() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200)

    make_checker(handler).check(target(url="https://api.example.test/v1/ping?x=1"))
    assert len(seen) == 1
    assert seen[0].url.host == PUBLIC_IP
    assert seen[0].headers["host"] == "api.example.test"
    assert seen[0].url.path == "/v1/ping" and seen[0].url.query == b"x=1"


def test_redirect_to_internal_address_is_blocked() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://169.254.169.254/latest/meta-data/"})

    outcome = make_checker(handler).check(target())
    assert outcome.success is False
    assert outcome.error_type == CheckErrorType.BLOCKED_TARGET


def test_redirect_to_hostname_resolving_privately_is_blocked() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(301, headers={"Location": "http://private.example.test/"})

    outcome = make_checker(handler).check(target())
    assert outcome.error_type == CheckErrorType.BLOCKED_TARGET


def test_safe_redirect_is_followed_and_sensitive_headers_dropped_cross_host() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if len(seen) == 1:
            return httpx.Response(302, headers={"Location": "https://other.example.test/final"})
        return httpx.Response(200)

    outcome = make_checker(handler).check(target(headers={"Authorization": "Bearer secret", "X-Trace": "1"}))
    assert outcome.success is True and outcome.status_code == 200
    assert seen[0].headers.get("authorization") == "Bearer secret"
    assert "authorization" not in seen[1].headers  # not leaked to another host
    assert seen[1].headers.get("x-trace") == "1"


def test_redirect_loop_is_cut_off() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "https://api.example.test/again"})

    outcome = make_checker(handler).check(target())
    assert outcome.success is False
    assert "redirect" in (outcome.error_message or "").lower()
    assert get_settings().max_redirects >= 1


def test_expected_redirect_status_is_not_followed() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(301, headers={"Location": "https://api.example.test/new"})

    outcome = make_checker(handler).check(target(expected_status="301"))
    assert outcome.success is True and outcome.status_code == 301
    assert len(calls) == 1


def test_post_body_and_method_are_sent() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(201)

    outcome = make_checker(handler).check(target(method="POST", body='{"ping": true}', expected_status="201"))
    assert outcome.success is True
    assert seen[0].method == "POST"
    assert seen[0].content == b'{"ping": true}'


def test_error_messages_are_truncated() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("x" * 5000, request=request)

    outcome = make_checker(handler).check(target())
    assert len(outcome.error_message or "") <= 500
