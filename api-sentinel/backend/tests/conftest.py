"""Test fixtures.

Environment variables are set BEFORE any ``app`` import so the settings object and
the SQLAlchemy engine are created for the test configuration (in-memory SQLite,
no Redis, no real DNS, no real HTTP).
"""

from __future__ import annotations

import os
import socket
from collections.abc import Iterator
from datetime import timedelta

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SECRET_KEY"] = "test-secret-key-only-for-the-test-suite-0123456789"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["ALLOW_PRIVATE_TARGETS"] = "false"
os.environ["SMTP_HOST"] = ""
os.environ["SMTP_FROM_EMAIL"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.api.deps import get_check_dispatcher  # noqa: E402
from app.core import rate_limit  # noqa: E402
from app.core.database import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base, CheckResult, MonitoredEndpoint, User  # noqa: E402
from app.utils import ssrf  # noqa: E402
from app.utils.time import utcnow  # noqa: E402

PUBLIC_IP = "93.184.216.34"
PASSWORD = "Sup3rSecret!"

FAKE_DNS = {
    "private.example.test": ["10.0.0.5"],
    "rebind.example.test": ["127.0.0.1"],
    "mixed.example.test": [PUBLIC_IP, "192.168.1.10"],
    "metadata.example.test": ["169.254.169.254"],
}


def fake_resolver(host: str, port: int) -> list[str]:
    if host.startswith("nxdomain"):
        raise socket.gaierror("Name or service not known")
    return FAKE_DNS.get(host, [PUBLIC_IP])


class FakeDispatcher:
    def __init__(self) -> None:
        self.dispatched: list[int] = []

    def dispatch(self, endpoint_id: int) -> None:
        self.dispatched.append(endpoint_id)


@pytest.fixture(autouse=True)
def _no_real_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ssrf, "default_resolver", fake_resolver)


@pytest.fixture(autouse=True)
def _fresh_database() -> Iterator[None]:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    rate_limit.reset_rate_limits()
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def db() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def dispatcher() -> FakeDispatcher:
    fake = FakeDispatcher()
    app.dependency_overrides[get_check_dispatcher] = lambda: fake
    return fake


@pytest.fixture
def client(dispatcher: FakeDispatcher) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


def register_and_login(client: TestClient, email: str, password: str = PASSWORD) -> dict[str, str]:
    response = client.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert response.status_code == 201, response.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.fixture
def auth_a(client: TestClient) -> dict[str, str]:
    return register_and_login(client, "alice@example.com")


@pytest.fixture
def auth_b(client: TestClient) -> dict[str, str]:
    return register_and_login(client, "bob@example.com")


def endpoint_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "name": "Payments API",
        "url": "https://api.example.test/health",
        "method": "GET",
        "interval_seconds": 60,
        "timeout_seconds": 10,
        "expected_status": "200",
    }
    payload.update(overrides)
    return payload


def create_endpoint(client: TestClient, headers: dict[str, str], **overrides: object) -> dict:
    response = client.post("/api/v1/endpoints", json=endpoint_payload(**overrides), headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def make_user(db: Session, email: str = "worker@example.com") -> User:
    user = User(email=email, hashed_password="x")
    db.add(user)
    db.commit()
    return user


def make_endpoint(db: Session, user: User, **overrides: object) -> MonitoredEndpoint:
    values: dict[str, object] = {
        "user_id": user.id,
        "name": "svc",
        "url": "https://svc.example.test/",
        "method": "GET",
        "interval_seconds": 60,
        "timeout_seconds": 10,
        "expected_status": "200",
        "failure_threshold": 3,
        "next_check_at": utcnow(),
    }
    values.update(overrides)
    endpoint = MonitoredEndpoint(**values)
    db.add(endpoint)
    db.commit()
    return endpoint


def seed_results(db: Session, endpoint_id: int, specs: list[tuple[int, bool, int | None, float | None]]) -> None:
    """``specs``: (minutes_ago, success, status_code, response_time_ms)."""
    now = utcnow()
    for minutes_ago, success, status_code, response_time in specs:
        db.add(
            CheckResult(
                endpoint_id=endpoint_id,
                checked_at=now - timedelta(minutes=minutes_ago),
                success=success,
                status_code=status_code,
                response_time_ms=response_time,
                error_type=None if success else "unexpected_status",
                error_message=None if success else "boom",
            )
        )
    db.commit()
