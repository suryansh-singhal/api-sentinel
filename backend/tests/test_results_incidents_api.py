"""Monitoring history, incidents, analytics and notification endpoints over HTTP."""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Incident, User
from app.utils.time import utcnow
from tests.conftest import create_endpoint, seed_results


def user_id(db: Session, email: str) -> int:
    return db.query(User).filter_by(email=email).one().id


def test_history_pagination_filtering_and_sorting(client: TestClient, auth_a: dict, db: Session) -> None:
    endpoint = create_endpoint(client, auth_a)
    seed_results(
        db,
        endpoint["id"],
        [
            (50, True, 200, 100.0),
            (40, True, 200, 300.0),
            (30, False, 500, 50.0),
            (20, True, 200, 200.0),
            (10, False, None, None),
        ],
    )
    base = f"/api/v1/endpoints/{endpoint['id']}/results"

    page = client.get(f"{base}?page_size=2", headers=auth_a).json()
    assert page["total"] == 5 and page["pages"] == 3 and len(page["items"]) == 2
    assert page["items"][0]["checked_at"] > page["items"][1]["checked_at"]  # newest first

    failures = client.get(f"{base}?success=false", headers=auth_a).json()
    assert failures["total"] == 2
    assert client.get(f"{base}?status_code=500", headers=auth_a).json()["total"] == 1

    slowest = client.get(f"{base}?sort_by=response_time_ms&order=desc&success=true", headers=auth_a).json()
    assert [i["response_time_ms"] for i in slowest["items"]] == [300.0, 200.0, 100.0]

    since = (utcnow() - timedelta(minutes=25)).isoformat()
    assert client.get(f"{base}", params={"date_from": since}, headers=auth_a).json()["total"] == 2
    reversed_range = client.get(
        base,
        params={"date_from": utcnow().isoformat(), "date_to": (utcnow() - timedelta(hours=1)).isoformat()},
        headers=auth_a,
    )
    assert reversed_range.status_code == 422


def test_incident_listing_detail_and_isolation(
    client: TestClient, auth_a: dict, auth_b: dict, db: Session
) -> None:
    endpoint = create_endpoint(client, auth_a)
    now = utcnow()
    db.add_all(
        [
            Incident(
                endpoint_id=endpoint["id"],
                status="resolved",
                started_at=now - timedelta(hours=2),
                resolved_at=now - timedelta(hours=1),
                failure_reason="boom",
                error_type="unexpected_status",
                last_status_code=500,
                failed_checks=4,
            ),
            Incident(
                endpoint_id=endpoint["id"],
                status="open",
                started_at=now - timedelta(minutes=5),
                failure_reason="timeout",
                error_type="timeout",
                failed_checks=3,
            ),
        ]
    )
    db.commit()

    listing = client.get("/api/v1/incidents", headers=auth_a).json()
    assert listing["total"] == 2
    assert listing["items"][0]["status"] == "open"  # newest first
    assert listing["items"][0]["endpoint_name"] == endpoint["name"]
    resolved = [i for i in listing["items"] if i["status"] == "resolved"][0]
    assert resolved["duration_seconds"] == 3600
    assert resolved["failure_reason"] == "boom"

    assert client.get("/api/v1/incidents?status=open", headers=auth_a).json()["total"] == 1
    assert client.get(f"/api/v1/incidents?endpoint_id={endpoint['id']}", headers=auth_a).json()["total"] == 2
    assert client.get("/api/v1/incidents?status=bogus", headers=auth_a).status_code == 422

    detail = client.get(f"/api/v1/incidents/{resolved['id']}", headers=auth_a)
    assert detail.status_code == 200

    # Another user sees nothing and cannot fetch by id.
    assert client.get("/api/v1/incidents", headers=auth_b).json()["total"] == 0
    assert client.get(f"/api/v1/incidents/{resolved['id']}", headers=auth_b).status_code == 404


def test_analytics_summary_counts_and_uptime(client: TestClient, auth_a: dict, db: Session) -> None:
    healthy = create_endpoint(client, auth_a, name="healthy")
    create_endpoint(client, auth_a, name="never-checked")
    paused = create_endpoint(client, auth_a, name="paused")
    client.post(f"/api/v1/endpoints/{paused['id']}/pause", headers=auth_a)

    seed_results(
        db,
        healthy["id"],
        [(5, True, 200, 100.0), (4, True, 200, 200.0), (3, True, 200, 300.0), (2, False, 500, 10.0)],
    )

    summary = client.get("/api/v1/analytics/summary?range=24h", headers=auth_a)
    assert summary.status_code == 200, summary.text
    body = summary.json()
    assert body["total_endpoints"] == 3
    assert body["paused_endpoints"] == 1
    assert body["total_checks"] == 4 and body["failed_checks"] == 1
    assert body["uptime_percentage"] == 75.0
    assert body["average_response_time_ms"] == 152.5  # mean of all checks that got an HTTP response

    assert client.get("/api/v1/analytics/summary?range=5y", headers=auth_a).status_code == 422


def test_analytics_empty_state_and_user_scoping(
    client: TestClient, auth_a: dict, auth_b: dict, db: Session
) -> None:
    endpoint = create_endpoint(client, auth_a)
    seed_results(db, endpoint["id"], [(5, True, 200, 100.0)])

    empty = client.get("/api/v1/analytics/summary", headers=auth_b).json()
    assert empty["total_endpoints"] == 0 and empty["total_checks"] == 0
    assert empty["uptime_percentage"] is None
    assert client.get("/api/v1/analytics/endpoints", headers=auth_b).json() == []


def test_timeseries_stats_and_overview(client: TestClient, auth_a: dict, db: Session) -> None:
    endpoint = create_endpoint(client, auth_a)
    seed_results(
        db, endpoint["id"], [(30, True, 200, 100.0), (20, False, 500, 400.0), (10, True, 200, 200.0)]
    )

    series = client.get(
        f"/api/v1/analytics/timeseries?range=1h&endpoint_id={endpoint['id']}", headers=auth_a
    ).json()
    assert series["bucket_seconds"] >= 60
    assert sum(p["checks"] for p in series["points"]) == 3
    assert sum(p["failures"] for p in series["points"]) == 1

    stats = client.get(f"/api/v1/endpoints/{endpoint['id']}/stats?range=24h", headers=auth_a).json()
    assert stats["total_checks"] == 3 and stats["failed_checks"] == 1
    assert stats["min_response_time_ms"] == 100.0 and stats["max_response_time_ms"] == 400.0

    overview = client.get("/api/v1/analytics/endpoints", headers=auth_a).json()
    assert len(overview) == 1 and overview[0]["checks"] == 3


def test_notification_status_and_test_email_without_smtp(client: TestClient, auth_a: dict) -> None:
    status = client.get("/api/v1/notifications/status", headers=auth_a).json()
    assert status["smtp_configured"] is False
    assert status["recipient"] == "alice@example.com"

    sent = client.post("/api/v1/notifications/test", headers=auth_a)
    assert sent.status_code == 200
    assert sent.json()["status"] == "skipped"  # the app stays functional without SMTP

    logs = client.get("/api/v1/notifications/logs", headers=auth_a).json()
    assert logs["total"] == 1 and logs["items"][0]["event"] == "test"


def test_health_endpoints(client: TestClient) -> None:
    assert client.get("/api/health").json()["status"] == "ok"
    ready = client.get("/api/health/ready")
    assert ready.status_code == 200 and ready.json()["checks"]["database"] == "ok"


def test_error_envelope_shape_and_request_id(client: TestClient) -> None:
    response = client.get("/api/v1/endpoints", headers={"X-Request-ID": "abc123"})
    assert response.status_code == 401
    assert response.headers["x-request-id"] == "abc123"
    error = response.json()["error"]
    assert set(error) == {"code", "message", "details", "request_id"}
    assert client.get("/api/v1/does-not-exist").status_code == 404
