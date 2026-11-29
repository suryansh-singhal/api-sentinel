"""Decides which endpoints are due and housekeeping of old data."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models import MonitoredEndpoint
from app.repositories.endpoint_repository import EndpointRepository
from app.repositories.result_repository import ResultRepository

logger = logging.getLogger(__name__)


def claim_due_endpoints(db: Session, now: datetime, limit: int) -> list[int]:
    """Atomically claim endpoints that are due and schedule their next run.

    Each candidate is claimed with a conditional ``UPDATE ... WHERE next_check_at <= now``.
    Only the dispatcher whose UPDATE affects the row gets the endpoint, so
    overlapping dispatcher runs can never queue the same check twice.
    """
    claimed: list[int] = []
    for endpoint_id, interval in EndpointRepository(db).list_due(now, limit):
        result = db.execute(
            update(MonitoredEndpoint)
            .where(
                MonitoredEndpoint.id == endpoint_id,
                MonitoredEndpoint.is_paused.is_(False),
                (MonitoredEndpoint.next_check_at.is_(None)) | (MonitoredEndpoint.next_check_at <= now),
            )
            .values(next_check_at=now + timedelta(seconds=interval))
        )
        if result.rowcount == 1:
            claimed.append(endpoint_id)
    db.commit()
    return claimed


def purge_old_results(db: Session, now: datetime, retention_days: int) -> int:
    deleted = ResultRepository(db).purge_before(now - timedelta(days=retention_days))
    db.commit()
    logger.info("Purged %s check results older than %s days", deleted, retention_days)
    return deleted
