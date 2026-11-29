"""Endpoint CRUD, validation, SSRF rejection, pause/resume and user data isolation."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.conftest import FakeDispatcher, create_endpoint, endpoint_payload


def test_create_endpoint_applies_defaults_and_is_listed(client: TestClient, auth_a: dict) -> None:
    created = client.post(
        "/api/v1/endpoints",
        json={"name": "Minimal", "url": "https://api.example.test/ping"},
        headers=auth_a,
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["method"] == "GET"
    assert body["interval_seconds"] == 60
    assert body["expected_status"] == "200-299"
    assert body["status"] == "unknown"
    assert body["is_paused"] is False
    assert body["next_check_at"] is not None  # first check is scheduled immediately

    listing = client.get("/api/v1/endpoints", headers=auth_a).json()
    assert listing["total"] == 1
    assert listing["items"][0]["id"] == body["id"]


def test_get_update_and_delete_endpoint(client: TestClient, auth_a: dict) -> None:
    endpoint = create_endpoint(client, auth_a, tags=["Prod", "payments"])
    assert endpoint["tags"] == ["payments", "prod"]  # normalised + sorted

    fetched = client.get(f"/api/v1/endpoints/{endpoint['id']}", headers=auth_a)
    assert fetched.status_code == 200

    patched = client.patch(
        f"/api/v1/endpoints/{endpoint['id']}",
        json={"name": "Renamed", "interval_seconds": 120, "expected_status": "200-204", "tags": ["only"]},
        headers=auth_a,
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["name"] == "Renamed"
    assert patched.json()["interval_seconds"] == 120
    assert patched.json()["tags"] == ["only"]
    assert patched.json()["url"] == endpoint["url"]  # untouched fields are preserved

    deleted = client.delete(f"/api/v1/endpoints/{endpoint['id']}", headers=auth_a)
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/endpoints/{endpoint['id']}", headers=auth_a).status_code == 404


def test_duplicate_name_is_rejected_per_user(client: TestClient, auth_a: dict, auth_b: dict) -> None:
    create_endpoint(client, auth_a, name="Shared Name")
    clash = client.post("/api/v1/endpoints", json=endpoint_payload(name="shared name"), headers=auth_a)
    assert clash.status_code == 409
    # a different user may reuse the name
    assert (
        client.post(
            "/api/v1/endpoints", json=endpoint_payload(name="Shared Name"), headers=auth_b
        ).status_code
        == 201
    )


@pytest.mark.parametrize(
    "overrides",
    [
        {"interval_seconds": 5},  # below minimum
        {"interval_seconds": 10_000_000},  # above maximum
        {"timeout_seconds": 0},
        {"timeout_seconds": 60, "interval_seconds": 60},  # timeout must be shorter than interval
        {"expected_status": "abc"},
        {"expected_status": "700"},
        {"method": "TRACE"},
        {"method": "GET", "request_body": '{"a": 1}'},  # body not allowed for GET
        {"tags": ["Bad Tag!"]},
        {"headers": {"Bad Header": "x"}},
        {"name": ""},
        {"unknown_field": 1},
    ],
)
def test_invalid_endpoint_payloads_return_422(client: TestClient, auth_a: dict, overrides: dict) -> None:
    response = client.post("/api/v1/endpoints", json=endpoint_payload(**overrides), headers=auth_a)
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "validation_error"


def test_post_endpoint_with_body_is_accepted(client: TestClient, auth_a: dict) -> None:
    created = create_endpoint(client, auth_a, method="POST", request_body='{"ping": true}')
    assert created["method"] == "POST"
    assert created["request_body"] == '{"ping": true}'


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/admin",
        "http://127.0.0.1:8080/",
        "http://10.1.2.3/",
        "http://192.168.1.1/",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]/",
        "http://private.example.test/",  # DNS resolves to 10.0.0.5 (fake resolver)
        "http://rebind.example.test/",  # DNS resolves to 127.0.0.1
        "http://mixed.example.test/",  # one public + one private answer
        "http://metadata.example.test/",
        "ftp://example.com/",
        "file:///etc/passwd",
        "http://user:pass@example.com/",
    ],
)
def test_ssrf_targets_are_rejected_on_create(client: TestClient, auth_a: dict, url: str) -> None:
    response = client.post("/api/v1/endpoints", json=endpoint_payload(url=url), headers=auth_a)
    assert response.status_code == 422, f"{url}: {response.text}"
    assert client.get("/api/v1/endpoints", headers=auth_a).json()["total"] == 0


def test_ssrf_targets_are_rejected_on_update(client: TestClient, auth_a: dict) -> None:
    endpoint = create_endpoint(client, auth_a)
    for url in ("http://localhost/", "http://private.example.test/"):
        response = client.patch(f"/api/v1/endpoints/{endpoint['id']}", json={"url": url}, headers=auth_a)
        assert response.status_code == 422
    assert client.get(f"/api/v1/endpoints/{endpoint['id']}", headers=auth_a).json()["url"] == endpoint["url"]


def test_unresolvable_host_is_accepted_at_save_time(client: TestClient, auth_a: dict) -> None:
    # An API that is not live yet can still be registered; it is re-validated on every check.
    response = client.post(
        "/api/v1/endpoints", json=endpoint_payload(url="https://nxdomain.example.test/"), headers=auth_a
    )
    assert response.status_code == 201


def test_sensitive_header_values_are_masked_and_preserved(client: TestClient, auth_a: dict) -> None:
    endpoint = create_endpoint(
        client, auth_a, headers={"Authorization": "Bearer super-secret-token", "X-Trace": "abc"}
    )
    assert "super-secret-token" not in str(endpoint)
    masked = endpoint["headers"]["Authorization"]
    assert masked != "Bearer super-secret-token"
    assert endpoint["headers"]["X-Trace"] == "abc"

    # Sending the masked placeholder back keeps the stored secret.
    patched = client.patch(
        f"/api/v1/endpoints/{endpoint['id']}",
        json={"headers": {"Authorization": masked, "X-Trace": "changed"}},
        headers=auth_a,
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["headers"]["Authorization"] == masked
    assert patched.json()["headers"]["X-Trace"] == "changed"


def test_masked_placeholder_without_stored_value_is_rejected(client: TestClient, auth_a: dict) -> None:
    endpoint = create_endpoint(client, auth_a, headers={"Authorization": "Bearer abc123456789"})
    masked = endpoint["headers"]["Authorization"]
    other = create_endpoint(client, auth_a, name="Other")
    response = client.patch(
        f"/api/v1/endpoints/{other['id']}", json={"headers": {"Authorization": masked}}, headers=auth_a
    )
    assert response.status_code == 422


def test_pause_and_resume(client: TestClient, auth_a: dict) -> None:
    endpoint = create_endpoint(client, auth_a)
    paused = client.post(f"/api/v1/endpoints/{endpoint['id']}/pause", headers=auth_a)
    assert paused.status_code == 200
    assert paused.json()["is_paused"] is True
    assert paused.json()["status"] == "paused"

    resumed = client.post(f"/api/v1/endpoints/{endpoint['id']}/resume", headers=auth_a)
    assert resumed.json()["is_paused"] is False
    assert resumed.json()["status"] == "unknown"


def test_manual_check_is_queued_unless_paused(
    client: TestClient, auth_a: dict, dispatcher: FakeDispatcher
) -> None:
    endpoint = create_endpoint(client, auth_a)
    queued = client.post(f"/api/v1/endpoints/{endpoint['id']}/check", headers=auth_a)
    assert queued.status_code == 202
    assert dispatcher.dispatched == [endpoint["id"]]

    client.post(f"/api/v1/endpoints/{endpoint['id']}/pause", headers=auth_a)
    refused = client.post(f"/api/v1/endpoints/{endpoint['id']}/check", headers=auth_a)
    assert refused.status_code == 409
    assert dispatcher.dispatched == [endpoint["id"]]


def test_list_filters_search_sort_and_pagination(client: TestClient, auth_a: dict) -> None:
    for index, name in enumerate(["alpha", "bravo", "charlie", "delta", "echo"]):
        create_endpoint(
            client,
            auth_a,
            name=name,
            url=f"https://{name}.example.test/health",
            tags=["even"] if index % 2 == 0 else ["odd"],
        )
    paused = client.get("/api/v1/endpoints?search=bravo", headers=auth_a).json()["items"][0]
    client.post(f"/api/v1/endpoints/{paused['id']}/pause", headers=auth_a)

    page = client.get("/api/v1/endpoints?page_size=2&page=2&sort_by=name&order=asc", headers=auth_a).json()
    assert [i["name"] for i in page["items"]] == ["charlie", "delta"]
    assert page["total"] == 5 and page["pages"] == 3

    assert client.get("/api/v1/endpoints?search=ECHO", headers=auth_a).json()["total"] == 1
    assert client.get("/api/v1/endpoints?tag=odd", headers=auth_a).json()["total"] == 2
    assert client.get("/api/v1/endpoints?status=paused", headers=auth_a).json()["total"] == 1
    assert client.get("/api/v1/endpoints?status=unknown", headers=auth_a).json()["total"] == 4
    assert client.get("/api/v1/endpoints?page_size=1000", headers=auth_a).status_code == 422
    assert client.get("/api/v1/endpoints?sort_by=password", headers=auth_a).status_code == 422


def test_search_treats_wildcards_literally(client: TestClient, auth_a: dict) -> None:
    create_endpoint(client, auth_a, name="plain")
    assert client.get("/api/v1/endpoints?search=%25", headers=auth_a).json()["total"] == 0


# ------------------------------------------------------------------ data isolation
def test_users_cannot_see_or_modify_each_others_endpoints(
    client: TestClient, auth_a: dict, auth_b: dict, dispatcher: FakeDispatcher
) -> None:
    mine = create_endpoint(client, auth_a, name="Alice only")
    eid = mine["id"]

    assert client.get("/api/v1/endpoints", headers=auth_b).json()["total"] == 0
    # 404 (not 403) so the existence of other users' resources is not revealed
    assert client.get(f"/api/v1/endpoints/{eid}", headers=auth_b).status_code == 404
    assert (
        client.patch(f"/api/v1/endpoints/{eid}", json={"name": "hacked"}, headers=auth_b).status_code == 404
    )
    assert client.delete(f"/api/v1/endpoints/{eid}", headers=auth_b).status_code == 404
    assert client.post(f"/api/v1/endpoints/{eid}/pause", headers=auth_b).status_code == 404
    assert client.post(f"/api/v1/endpoints/{eid}/resume", headers=auth_b).status_code == 404
    assert client.post(f"/api/v1/endpoints/{eid}/check", headers=auth_b).status_code == 404
    assert client.get(f"/api/v1/endpoints/{eid}/results", headers=auth_b).status_code == 404
    assert client.get(f"/api/v1/endpoints/{eid}/stats", headers=auth_b).status_code == 404
    assert client.get(f"/api/v1/analytics/timeseries?endpoint_id={eid}", headers=auth_b).status_code == 404
    assert dispatcher.dispatched == []

    still_there = client.get(f"/api/v1/endpoints/{eid}", headers=auth_a)
    assert still_there.status_code == 200
    assert still_there.json()["name"] == "Alice only"
