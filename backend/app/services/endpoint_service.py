from __future__ import annotations

import logging
from typing import Protocol

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import ConflictError, DomainValidationError, NotFoundError
from app.models import EndpointTag, MonitoredEndpoint, User
from app.repositories.endpoint_repository import EndpointRepository
from app.schemas.common import Page
from app.schemas.endpoint import EndpointCreate, EndpointRead, EndpointUpdate, check_cross_field_rules
from app.services import endpoint_mapper
from app.utils import ssrf
from app.utils.crypto import SecretBox, get_secret_box
from app.utils.headers import MASK
from app.utils.time import utcnow

logger = logging.getLogger(__name__)

# Changing any of these means the next check should run promptly with the new config.
_MONITORING_FIELDS = {
    "url",
    "method",
    "headers",
    "request_body",
    "timeout_seconds",
    "interval_seconds",
    "expected_status",
}


class CheckDispatcher(Protocol):
    """Queues an immediate check (implemented with Celery; faked in tests)."""

    def dispatch(self, endpoint_id: int) -> None: ...


class EndpointService:
    def __init__(
        self, db: Session, *, settings: Settings | None = None, secret_box: SecretBox | None = None
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self._box = secret_box or get_secret_box()
        self.endpoints = EndpointRepository(db)

    # -------------------------------------------------------------------- queries
    def get_owned(self, user_id: int, endpoint_id: int) -> MonitoredEndpoint:
        endpoint = self.endpoints.get_for_user(user_id, endpoint_id)
        if endpoint is None:  # 404 (not 403) so other users' IDs are not revealed
            raise NotFoundError("Endpoint not found")
        return endpoint

    def get(self, user: User, endpoint_id: int) -> EndpointRead:
        return endpoint_mapper.to_read(self.get_owned(user.id, endpoint_id), self._box)

    def list_page(
        self,
        user: User,
        *,
        search: str | None,
        status: str | None,
        method: str | None,
        tag: str | None,
        sort_by: str,
        order: str,
        page: int,
        page_size: int,
    ) -> Page[EndpointRead]:
        items, total = self.endpoints.list_for_user(
            user.id,
            search=search,
            status=status,
            method=method,
            tag=tag,
            sort_by=sort_by,
            order=order,
            page=page,
            page_size=page_size,
        )
        return Page.build([endpoint_mapper.to_read(e, self._box) for e in items], total, page, page_size)

    # ------------------------------------------------------------------- commands
    def create(self, user: User, data: EndpointCreate) -> EndpointRead:
        if self.endpoints.name_exists(user.id, data.name):
            raise ConflictError("You already have an endpoint with this name")
        self._validate_target_url(data.url)

        endpoint = MonitoredEndpoint(
            user_id=user.id,
            name=data.name,
            url=data.url,
            method=data.method.value,
            interval_seconds=data.interval_seconds,
            timeout_seconds=data.timeout_seconds,
            expected_status=data.expected_status,
            headers_encrypted=endpoint_mapper.encode_headers(data.headers, self._box),
            request_body=data.request_body,
            failure_threshold=data.failure_threshold,
            next_check_at=utcnow(),  # first check as soon as the scheduler runs
        )
        endpoint.tag_rows = [EndpointTag(tag=t) for t in data.tags]
        self.endpoints.add(endpoint)
        self.db.commit()
        logger.info("Endpoint created id=%s user_id=%s", endpoint.id, user.id)
        return endpoint_mapper.to_read(endpoint, self._box)

    def update(self, user: User, endpoint_id: int, data: EndpointUpdate) -> EndpointRead:
        endpoint = self.get_owned(user.id, endpoint_id)
        changes = data.model_dump(exclude_unset=True)

        merged_method = changes.get("method", endpoint.method)
        merged_timeout = changes.get("timeout_seconds", endpoint.timeout_seconds)
        merged_interval = changes.get("interval_seconds", endpoint.interval_seconds)
        merged_body = changes.get("request_body", endpoint.request_body)
        try:
            check_cross_field_rules(str(merged_method), merged_timeout, merged_interval, merged_body)
        except ValueError as exc:
            raise DomainValidationError(str(exc)) from exc

        if "name" in changes and changes["name"].lower() != endpoint.name.lower():
            if self.endpoints.name_exists(user.id, changes["name"], exclude_id=endpoint.id):
                raise ConflictError("You already have an endpoint with this name")
        if "url" in changes:
            self._validate_target_url(changes["url"])

        if "headers" in changes:
            endpoint.headers_encrypted = endpoint_mapper.encode_headers(
                self._resolve_masked_headers(endpoint, changes["headers"]), self._box
            )
        if "tags" in changes:
            self._sync_tags(endpoint, changes["tags"])
        for field in (
            "name",
            "url",
            "interval_seconds",
            "timeout_seconds",
            "expected_status",
            "request_body",
            "failure_threshold",
        ):
            if field in changes:
                setattr(endpoint, field, changes[field])
        if "method" in changes:
            endpoint.method = changes["method"].value

        if _MONITORING_FIELDS & changes.keys() and not endpoint.is_paused:
            endpoint.next_check_at = utcnow()
        self.db.commit()
        return endpoint_mapper.to_read(endpoint, self._box)

    def delete(self, user: User, endpoint_id: int) -> None:
        endpoint = self.get_owned(user.id, endpoint_id)
        self.endpoints.delete(endpoint)  # results/incidents removed by ON DELETE CASCADE
        self.db.commit()
        logger.info("Endpoint deleted id=%s user_id=%s", endpoint_id, user.id)

    def set_paused(self, user: User, endpoint_id: int, paused: bool) -> EndpointRead:
        endpoint = self.get_owned(user.id, endpoint_id)
        if endpoint.is_paused != paused:
            endpoint.is_paused = paused
            if not paused:
                endpoint.next_check_at = utcnow()  # resume with an immediate check
            self.db.commit()
        return endpoint_mapper.to_read(endpoint, self._box)

    def request_check(self, user: User, endpoint_id: int, dispatcher: CheckDispatcher) -> None:
        endpoint = self.get_owned(user.id, endpoint_id)
        if endpoint.is_paused:
            raise ConflictError("Endpoint is paused; resume it before running a check")
        dispatcher.dispatch(endpoint.id)

    # -------------------------------------------------------------------- helpers
    def _validate_target_url(self, url: str) -> None:
        try:
            ssrf.validate_url_for_storage(url, allow_private=self.settings.allow_private_targets)
        except ssrf.TargetBlockedError as exc:
            raise DomainValidationError.for_field("url", str(exc)) from exc

    def _resolve_masked_headers(
        self, endpoint: MonitoredEndpoint, new_headers: dict[str, str]
    ) -> dict[str, str]:
        """Swap masked placeholders back to the stored secret values."""
        existing = {k.lower(): v for k, v in endpoint_mapper.decode_headers(endpoint, self._box).items()}
        resolved: dict[str, str] = {}
        for name, value in new_headers.items():
            if value == MASK:
                if name.lower() not in existing:
                    raise DomainValidationError.for_field(
                        "headers", f"Header {name!r} has no stored value to keep; provide a value"
                    )
                value = existing[name.lower()]
            resolved[name] = value
        return resolved

    @staticmethod
    def _sync_tags(endpoint: MonitoredEndpoint, tags: list[str]) -> None:
        wanted = set(tags)
        current = {row.tag: row for row in endpoint.tag_rows}
        for tag, row in current.items():
            if tag not in wanted:
                endpoint.tag_rows.remove(row)
        for tag in wanted - current.keys():
            endpoint.tag_rows.append(EndpointTag(tag=tag))
