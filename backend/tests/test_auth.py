"""Registration, login and authentication/authorization failures."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import User
from tests.conftest import PASSWORD, register_and_login


def test_register_creates_user_without_exposing_secrets(client: TestClient, db: Session) -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "New.User@Example.com", "password": PASSWORD, "full_name": "New User"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "new.user@example.com"  # normalised
    assert "password" not in body and "hashed_password" not in body

    stored = db.query(User).filter_by(email="new.user@example.com").one()
    assert stored.hashed_password != PASSWORD
    assert stored.hashed_password.startswith("$argon2")


def test_register_duplicate_email_conflicts(client: TestClient) -> None:
    payload = {"email": "dup@example.com", "password": PASSWORD}
    assert client.post("/api/v1/auth/register", json=payload).status_code == 201
    second = client.post("/api/v1/auth/register", json={**payload, "email": "DUP@example.com"})
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "conflict"


def test_register_rejects_weak_password_and_bad_email(client: TestClient) -> None:
    weak = client.post("/api/v1/auth/register", json={"email": "a@example.com", "password": "short1"})
    assert weak.status_code == 422
    no_digit = client.post(
        "/api/v1/auth/register", json={"email": "a@example.com", "password": "onlyletters"}
    )
    assert no_digit.status_code == 422
    bad_email = client.post("/api/v1/auth/register", json={"email": "not-an-email", "password": PASSWORD})
    assert bad_email.status_code == 422
    # validation errors must never echo the submitted password back
    assert "onlyletters" not in no_digit.text


def test_login_returns_bearer_token(client: TestClient) -> None:
    client.post("/api/v1/auth/register", json={"email": "u@example.com", "password": PASSWORD})
    response = client.post("/api/v1/auth/login", json={"email": "u@example.com", "password": PASSWORD})
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["expires_in"] > 0
    assert body["user"]["email"] == "u@example.com"


def test_login_wrong_password_and_unknown_user_look_identical(client: TestClient) -> None:
    client.post("/api/v1/auth/register", json={"email": "u@example.com", "password": PASSWORD})
    wrong = client.post("/api/v1/auth/login", json={"email": "u@example.com", "password": "Wrong-pass1"})
    unknown = client.post("/api/v1/auth/login", json={"email": "ghost@example.com", "password": PASSWORD})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]
    assert wrong.headers["www-authenticate"] == "Bearer"


def test_oauth2_form_token_endpoint_for_swagger(client: TestClient) -> None:
    client.post("/api/v1/auth/register", json={"email": "u@example.com", "password": PASSWORD})
    response = client.post("/api/v1/auth/token", data={"username": "u@example.com", "password": PASSWORD})
    assert response.status_code == 200
    assert response.json()["access_token"]


def test_protected_routes_require_authentication(client: TestClient) -> None:
    for path in (
        "/api/v1/users/me",
        "/api/v1/endpoints",
        "/api/v1/incidents",
        "/api/v1/analytics/summary",
        "/api/v1/notifications/status",
    ):
        response = client.get(path)
        assert response.status_code == 401, path
        assert response.json()["error"]["code"] == "authentication_failed"


def test_invalid_and_tampered_tokens_are_rejected(client: TestClient) -> None:
    headers = register_and_login(client, "u@example.com")
    token = headers["Authorization"].split()[1]
    tampered = token[:-4] + ("AAAA" if not token.endswith("AAAA") else "BBBB")

    for bad in ("garbage", tampered):
        response = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {bad}"})
        assert response.status_code == 401


def test_token_for_deleted_or_inactive_user_is_rejected(client: TestClient, db: Session) -> None:
    headers = register_and_login(client, "u@example.com")
    user = db.query(User).filter_by(email="u@example.com").one()
    user.is_active = False
    db.commit()
    assert client.get("/api/v1/users/me", headers=headers).status_code == 401
    login = client.post("/api/v1/auth/login", json={"email": "u@example.com", "password": PASSWORD})
    assert login.status_code == 401


def test_me_profile_update_and_password_change(client: TestClient) -> None:
    headers = register_and_login(client, "u@example.com")
    me = client.get("/api/v1/users/me", headers=headers)
    assert me.status_code == 200 and me.json()["email"] == "u@example.com"

    updated = client.patch(
        "/api/v1/users/me",
        json={"full_name": "Ada", "alert_email": "alerts@example.com", "email_alerts_enabled": False},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["alert_email"] == "alerts@example.com"
    assert updated.json()["email_alerts_enabled"] is False

    wrong = client.post(
        "/api/v1/users/me/password",
        json={"current_password": "nope-nope1", "new_password": "N3w-password!"},
        headers=headers,
    )
    assert wrong.status_code == 422

    ok = client.post(
        "/api/v1/users/me/password",
        json={"current_password": PASSWORD, "new_password": "N3w-password!"},
        headers=headers,
    )
    assert ok.status_code == 204
    relogin = client.post("/api/v1/auth/login", json={"email": "u@example.com", "password": "N3w-password!"})
    assert relogin.status_code == 200


def test_login_is_rate_limited(client: TestClient) -> None:
    from app.core import rate_limit
    from app.core.config import get_settings

    settings = get_settings()
    object.__setattr__(settings, "rate_limit_enabled", True)
    try:
        rate_limit.reset_rate_limits()
        limit = settings.rate_limit_login_per_minute
        statuses = [
            client.post(
                "/api/v1/auth/login", json={"email": "x@example.com", "password": "Whatever1"}
            ).status_code
            for _ in range(limit + 1)
        ]
        assert statuses[:limit] == [401] * limit
        assert statuses[-1] == 429
    finally:
        object.__setattr__(settings, "rate_limit_enabled", False)
        rate_limit.reset_rate_limits()
