"""Dispatcher claim logic: due endpoints are queued once, paused ones never."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy.orm import Session

from app.services.scheduler_service import claim_due_endpoints, purge_old_results
from app.utils.time import utcnow
from tests.conftest import make_endpoint, make_user, seed_results


def test_due_endpoints_are_claimed_once_and_rescheduled(db: Session) -> None:
    user = make_user(db)
    due = make_endpoint(db, user, name="due", next_check_at=utcnow() - timedelta(seconds=5))
    make_endpoint(db, user, name="later", next_check_at=utcnow() + timedelta(minutes=5))
    make_endpoint(db, user, name="paused", is_paused=True, next_check_at=utcnow() - timedelta(minutes=5))
    now = utcnow()

    assert claim_due_endpoints(db, now, 100) == [due.id]
    assert claim_due_endpoints(db, now, 100) == []  # second dispatcher run: nothing left to claim

    db.refresh(due)
    assert due.next_check_at > now


def test_batch_limit_is_respected(db: Session) -> None:
    user = make_user(db)
    for i in range(5):
        make_endpoint(db, user, name=f"e{i}", next_check_at=utcnow() - timedelta(seconds=i + 1))
    assert len(claim_due_endpoints(db, utcnow(), 3)) == 3


def test_old_results_are_purged(db: Session) -> None:
    endpoint = make_endpoint(db, make_user(db))
    seed_results(db, endpoint.id, [(60 * 24 * 40, True, 200, 10.0), (5, True, 200, 10.0)])
    assert purge_old_results(db, utcnow(), 30) == 1
