"""Small sliding/fixed-window rate limiter with in-memory and Redis backends.

* In-memory: exact sliding window, per-process (fine for one API replica and tests).
* Redis: fixed window via ``INCR``/``EXPIRE``, shared across replicas. Enabled by
  setting ``RATE_LIMIT_STORAGE_URL``. If Redis is unreachable the limiter fails
  *open* (and logs) so an infrastructure hiccup never locks users out.
"""

from __future__ import annotations

import logging
import math
import time
from collections import defaultdict, deque
from collections.abc import Callable
from threading import Lock
from typing import Protocol

from fastapi import Request

from app.core.config import Settings, get_settings
from app.core.exceptions import RateLimitExceededError

logger = logging.getLogger(__name__)


class RateLimitBackend(Protocol):
    def hit(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        """Register a hit. Returns ``(allowed, retry_after_seconds)``."""


class InMemoryBackend:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def hit(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > 10_000:
                self._evict(now, window_seconds)
            queue = self._hits[key]
            while queue and queue[0] <= now - window_seconds:
                queue.popleft()
            if len(queue) >= limit:
                return False, max(1, math.ceil(queue[0] + window_seconds - now))
            queue.append(now)
            return True, 0

    def _evict(self, now: float, window_seconds: int) -> None:
        for key in [k for k, q in self._hits.items() if not q or q[-1] <= now - window_seconds]:
            del self._hits[key]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


class RedisBackend:
    def __init__(self, url: str) -> None:
        import redis

        self._client = redis.Redis.from_url(url, socket_timeout=1, socket_connect_timeout=1)

    def hit(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        redis_key = f"sentinel:ratelimit:{key}"
        pipe = self._client.pipeline()
        pipe.incr(redis_key)
        pipe.ttl(redis_key)
        count, ttl = pipe.execute()
        if count == 1 or ttl < 0:
            self._client.expire(redis_key, window_seconds)
            ttl = window_seconds
        if count > limit:
            return False, max(1, int(ttl))
        return True, 0


_backend: RateLimitBackend | None = None
_backend_lock = Lock()


def get_backend(settings: Settings | None = None) -> RateLimitBackend:
    global _backend
    if _backend is None:
        with _backend_lock:
            if _backend is None:
                settings = settings or get_settings()
                if settings.rate_limit_storage_url:
                    _backend = RedisBackend(settings.rate_limit_storage_url)
                else:
                    _backend = InMemoryBackend()
    return _backend


def reset_rate_limits() -> None:
    """Drop all counters and the cached backend (used by tests)."""
    global _backend
    _backend = None


def enforce_rate_limit(scope: str, identity: str, limit: int, window_seconds: int = 60) -> None:
    """Raise :class:`RateLimitExceededError` when ``identity`` exceeded ``limit``."""
    if not get_settings().rate_limit_enabled:
        return
    try:
        allowed, retry_after = get_backend().hit(f"{scope}:{identity}", limit, window_seconds)
    except Exception:  # fail open on backend problems
        logger.warning("Rate limit backend error; allowing request", exc_info=True)
        return
    if not allowed:
        logger.warning("Rate limit exceeded scope=%s identity=%s", scope, identity)
        raise RateLimitExceededError(retry_after)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def ip_rate_limit(scope: str, limit_getter: Callable[[Settings], int]) -> Callable[[Request], None]:
    """Build a FastAPI dependency limiting a route per client IP per minute."""

    def dependency(request: Request) -> None:
        enforce_rate_limit(scope, client_ip(request), limit_getter(get_settings()))

    return dependency
