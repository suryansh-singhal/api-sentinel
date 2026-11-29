"""Create a demo account with endpoints and synthetic history (for screenshots / demos).

Usage (after ``alembic upgrade head``)::

    python -m app.scripts.seed_demo

Login: demo@apisentinel.dev / Demo12345
"""

from __future__ import annotations

import random
from datetime import timedelta

from app.core.database import session_scope
from app.core.passwords import hash_password
from app.models import CheckResult, EndpointTag, Incident, MonitoredEndpoint, User
from app.utils.time import utcnow

EMAIL = "demo@apisentinel.dev"
PASSWORD = "Demo12345"

# (name, url, base latency ms, failure rate, tags)
DEMO_ENDPOINTS = [
    ("GitHub API", "https://api.github.com/zen", 180, 0.01, ["public", "vcs"]),
    ("JSONPlaceholder", "https://jsonplaceholder.typicode.com/todos/1", 120, 0.02, ["public"]),
    ("HTTPBin Status", "https://httpbin.org/status/200", 260, 0.04, ["testing"]),
    ("Flaky Service", "https://flaky.example.com/health", 400, 0.35, ["demo"]),
]
HISTORY_HOURS = 48
INTERVAL_MINUTES = 5


def main() -> None:
    rng = random.Random(42)
    now = utcnow()
    with session_scope() as db:
        if db.query(User).filter_by(email=EMAIL).first():
            print(f"{EMAIL} already exists; nothing to do.")
            return
        user = User(email=EMAIL, hashed_password=hash_password(PASSWORD), full_name="Demo User")
        db.add(user)
        db.flush()

        for name, url, base_ms, failure_rate, tags in DEMO_ENDPOINTS:
            endpoint = MonitoredEndpoint(
                user_id=user.id,
                name=name,
                url=url,
                method="GET",
                interval_seconds=INTERVAL_MINUTES * 60,
                timeout_seconds=10,
                expected_status="200-299",
                failure_threshold=3,
                next_check_at=now + timedelta(seconds=30),
            )
            endpoint.tag_rows = [EndpointTag(tag=t) for t in tags]
            db.add(endpoint)
            db.flush()

            streak = 0
            outage_started = None
            last = None
            for step in range(HISTORY_HOURS * 60 // INTERVAL_MINUTES, 0, -1):
                at = now - timedelta(minutes=step * INTERVAL_MINUTES)
                failed = rng.random() < failure_rate
                last = CheckResult(
                    endpoint_id=endpoint.id,
                    checked_at=at,
                    success=not failed,
                    status_code=None if failed and rng.random() < 0.5 else (503 if failed else 200),
                    response_time_ms=round(max(20.0, rng.gauss(base_ms, base_ms * 0.25)), 2),
                    error_type="unexpected_status" if failed else None,
                    error_message="Expected status 200-299 but received 503" if failed else None,
                )
                if last.success is False and last.status_code is None:
                    last.response_time_ms, last.error_type = None, "timeout"
                    last.error_message = "Request timed out after 10s"
                db.add(last)

                streak = streak + 1 if failed else 0
                if failed and outage_started is None:
                    outage_started = at
                if streak == 3:
                    db.add(
                        Incident(
                            endpoint_id=endpoint.id,
                            status="resolved",
                            started_at=outage_started,
                            resolved_at=at + timedelta(minutes=INTERVAL_MINUTES * 2),
                            failure_reason=last.error_message,
                            error_type=last.error_type,
                            last_status_code=last.status_code,
                            failed_checks=3,
                        )
                    )
                if not failed:
                    outage_started = None

            if last is not None:
                endpoint.current_status = "up" if last.success else "down"
                endpoint.last_checked_at = last.checked_at
                endpoint.last_status_code = last.status_code
                endpoint.last_response_time_ms = last.response_time_ms
        db.commit()
    print(f"Seeded demo data. Log in with {EMAIL} / {PASSWORD}")


if __name__ == "__main__":
    main()
