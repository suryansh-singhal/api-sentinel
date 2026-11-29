"""Performs a single HTTP health check safely.

Security model (see also ``app.utils.ssrf``):

1. Every hop (initial URL *and* each redirect) is validated and resolved by us.
2. We connect to the validated IP address directly ("pinning") and send the
   original hostname via the ``Host`` header and TLS SNI, so certificate
   verification still happens against the real hostname while DNS rebinding
   between "validate" and "connect" is impossible.
3. Redirects are followed manually with a hop limit, and sensitive headers are
   dropped when a redirect leaves the original host.
4. The response body is never downloaded: we only wait for the status line and
   headers, which bounds memory and bandwidth use.
"""

from __future__ import annotations

import logging
import ssl
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit

import httpx

from app.core.config import Settings, get_settings
from app.core.enums import CheckErrorType
from app.utils import ssrf
from app.utils.headers import is_sensitive_header
from app.utils.status_codes import status_matches

logger = logging.getLogger(__name__)

REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
MAX_ERROR_LENGTH = 500
MAX_ADDRESSES_TRIED = 3


@dataclass(frozen=True)
class CheckTarget:
    """Immutable snapshot of everything needed to run one check."""

    endpoint_id: int
    url: str
    method: str
    timeout_seconds: int
    expected_status: str
    headers: dict[str, str] = field(default_factory=dict)
    body: str | None = None


@dataclass(frozen=True)
class CheckOutcome:
    success: bool
    status_code: int | None
    response_time_ms: float
    error_type: str | None = None
    error_message: str | None = None


class HealthChecker:
    def __init__(
        self,
        *,
        settings: Settings | None = None,
        transport: httpx.BaseTransport | None = None,
        resolver: ssrf.Resolver | None = None,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self._settings = settings or get_settings()
        self._transport = transport  # injectable for tests (httpx.MockTransport)
        self._resolver = resolver
        self._clock = clock

    # ------------------------------------------------------------------ public
    def check(self, target: CheckTarget) -> CheckOutcome:
        started = self._clock()
        try:
            status = self._follow(target, started)
        except ssrf.TargetBlockedError as exc:
            return self._failure(started, CheckErrorType.BLOCKED_TARGET, str(exc))
        except ssrf.TargetResolutionError as exc:
            return self._failure(started, CheckErrorType.DNS_ERROR, str(exc))
        except httpx.TimeoutException:
            return self._failure(
                started, CheckErrorType.TIMEOUT, f"Request timed out after {target.timeout_seconds}s"
            )
        except httpx.ConnectError as exc:
            if _is_ssl_error(exc):
                return self._failure(started, CheckErrorType.SSL_ERROR, f"TLS error: {exc}")
            return self._failure(started, CheckErrorType.CONNECTION_ERROR, f"Connection failed: {exc}")
        except _TooManyRedirects:
            return self._failure(
                started,
                CheckErrorType.REQUEST_ERROR,
                f"Too many redirects (more than {self._settings.max_redirects})",
            )
        except (httpx.RequestError, httpx.InvalidURL, ValueError) as exc:
            logger.info("Check request error for endpoint %s: %s", target.endpoint_id, exc)
            return self._failure(started, CheckErrorType.REQUEST_ERROR, f"{type(exc).__name__}: {exc}")

        elapsed_ms = self._elapsed_ms(started)
        if status_matches(target.expected_status, status):
            return CheckOutcome(True, status, elapsed_ms)
        return CheckOutcome(
            False,
            status,
            elapsed_ms,
            CheckErrorType.UNEXPECTED_STATUS,
            f"Expected status {target.expected_status} but received {status}",
        )

    # ----------------------------------------------------------------- internals
    def _follow(self, target: CheckTarget, started: float) -> int:
        """Send the request, following redirects manually; return the final status code."""
        url = target.url
        method = target.method
        body = target.body
        headers = dict(target.headers)
        deadline = started + target.timeout_seconds

        with httpx.Client(transport=self._transport, follow_redirects=False, trust_env=False) as client:
            for _ in range(self._settings.max_redirects + 1):
                remaining = deadline - self._clock()
                if remaining <= 0:
                    raise httpx.ReadTimeout("overall timeout exceeded")

                validated = ssrf.validate_target(
                    url,
                    resolver=self._resolver,
                    allow_private=self._settings.allow_private_targets,
                )
                response = self._send(client, method, validated, headers, body, remaining)
                try:
                    status = response.status_code
                    location = response.headers.get("location")
                finally:
                    response.close()

                should_follow = (
                    status in REDIRECT_STATUSES
                    and bool(location)
                    and not status_matches(target.expected_status, status)
                )
                if not should_follow:
                    return status

                next_url = urljoin(url, location or "")
                if urlsplit(next_url).hostname != urlsplit(url).hostname:
                    headers = {k: v for k, v in headers.items() if not is_sensitive_header(k)}
                if status in (301, 302, 303) and method not in ("GET", "HEAD"):
                    method, body = "GET", None
                url = next_url
        raise _TooManyRedirects

    def _send(
        self,
        client: httpx.Client,
        method: str,
        target: ssrf.ValidatedTarget,
        headers: dict[str, str],
        body: str | None,
        timeout: float,
    ) -> httpx.Response:
        host_header = f"[{target.hostname}]" if ":" in target.hostname else target.hostname
        if not target.is_default_port:
            host_header = f"{host_header}:{target.port}"
        request_headers = {"User-Agent": self._settings.user_agent, **headers, "Host": host_header}
        extensions = {"sni_hostname": target.hostname} if target.scheme == "https" else {}

        last_error: httpx.ConnectError | None = None
        for address in target.addresses[:MAX_ADDRESSES_TRIED]:
            ip_host = f"[{address}]" if ":" in address else address
            pinned_url = f"{target.scheme}://{ip_host}:{target.port}{target.path_query}"
            request = client.build_request(
                method,
                pinned_url,
                headers=request_headers,
                content=body.encode("utf-8") if body else None,
                timeout=timeout,
                extensions=extensions,
            )
            try:
                return client.send(request, stream=True)
            except httpx.ConnectError as exc:  # try the next resolved address
                last_error = exc
        assert last_error is not None
        raise last_error

    def _elapsed_ms(self, started: float) -> float:
        return round((self._clock() - started) * 1000, 2)

    def _failure(self, started: float, error_type: CheckErrorType, message: str) -> CheckOutcome:
        return CheckOutcome(
            success=False,
            status_code=None,
            response_time_ms=self._elapsed_ms(started),
            error_type=error_type.value,
            error_message=message[:MAX_ERROR_LENGTH],
        )


class _TooManyRedirects(Exception):
    pass


def _is_ssl_error(exc: BaseException) -> bool:
    current: BaseException | None = exc
    while current is not None:
        if isinstance(current, ssl.SSLError):
            return True
        current = current.__cause__ or current.__context__
    return "ssl" in str(exc).lower() or "certificate" in str(exc).lower()
