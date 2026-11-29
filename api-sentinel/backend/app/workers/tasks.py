"""Celery tasks: scheduling, executing checks, sending alerts, housekeeping."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager

from celery.exceptions import SoftTimeLimitExceeded

from app.core.config import get_settings
from app.core.database import session_scope
from app.services.health_checker import HealthChecker
from app.services.monitoring_service import MonitoringService
from app.services.notification_service import NotificationService
from app.services.scheduler_service import claim_due_endpoints, purge_old_results
from app.utils.time import utcnow
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

CHECK_TIME_LIMIT = 120
LOCK_TTL_SECONDS = CHECK_TIME_LIMIT + 10


@contextmanager
def endpoint_lock(endpoint_id: int) -> Iterator[bool]:
    """Redis lock guaranteeing that two checks of one endpoint never overlap.

    Yields ``True`` if the lock was acquired. If Redis is unreachable we fail open
    (the DB-level claim in the dispatcher still prevents most duplicates).
    """
    import redis
    from redis.exceptions import RedisError

    lock = None
    acquired = False
    try:
        client = redis.Redis.from_url(get_settings().redis_url, socket_timeout=2, socket_connect_timeout=2)
        lock = client.lock(f"sentinel:check-lock:{endpoint_id}", timeout=LOCK_TTL_SECONDS)
        acquired = bool(lock.acquire(blocking=False))
    except RedisError:
        logger.warning("Redis lock unavailable; running check for endpoint %s without it", endpoint_id)
        lock, acquired = None, True
    try:
        yield acquired
    finally:
        if lock is not None and acquired:
            try:
                lock.release()
            except RedisError:
                logger.debug("Lock for endpoint %s expired before release", endpoint_id)
            except Exception:  # LockError when the TTL expired first
                logger.debug("Lock for endpoint %s not owned at release", endpoint_id)


def enqueue_notification(incident_id: int, event: str) -> None:
    send_incident_notification.delay(incident_id, event)


@celery_app.task(name="monitoring.dispatch_due_checks")
def dispatch_due_checks() -> int:
    """Beat task: queue a ``run_check`` for every endpoint that is due."""
    settings = get_settings()
    with session_scope() as db:
        endpoint_ids = claim_due_endpoints(db, utcnow(), settings.dispatch_batch_size)
    for endpoint_id in endpoint_ids:
        run_check.delay(endpoint_id)
    if endpoint_ids:
        logger.info("Dispatched %s checks", len(endpoint_ids))
    return len(endpoint_ids)


@celery_app.task(
    name="monitoring.run_check", soft_time_limit=CHECK_TIME_LIMIT - 20, time_limit=CHECK_TIME_LIMIT
)
def run_check(endpoint_id: int) -> str:
    with endpoint_lock(endpoint_id) as acquired:
        if not acquired:
            logger.info("Skipping check for endpoint %s: previous check still running", endpoint_id)
            return "skipped"
        try:
            with session_scope() as db:
                service = MonitoringService(db, HealthChecker(), notify=enqueue_notification)
                result = service.run_check(endpoint_id)
        except SoftTimeLimitExceeded:
            logger.error("Check for endpoint %s exceeded its time limit", endpoint_id)
            return "timeout"
    return "checked" if result is not None else "skipped"


@celery_app.task(name="monitoring.send_incident_notification")
def send_incident_notification(incident_id: int, event: str) -> str:
    with session_scope() as db:
        log = NotificationService(db).notify_incident_event(incident_id, event)
    return log.status if log else "ignored"


@celery_app.task(name="monitoring.purge_old_results")
def purge_old_results_task() -> int:
    settings = get_settings()
    with session_scope() as db:
        return purge_old_results(db, utcnow(), settings.result_retention_days)
