from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession, Pagination
from app.core.config import get_settings
from app.core.rate_limit import enforce_rate_limit
from app.repositories.notification_repository import NotificationRepository
from app.schemas.common import ErrorResponse, Page
from app.schemas.notification import (
    NotificationLogRead,
    NotificationStatusRead,
    TestNotificationResult,
)
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/notifications", tags=["Notifications"], responses={401: {"model": ErrorResponse}})


@router.get("/status", response_model=NotificationStatusRead, summary="Is SMTP configured?")
def notification_status(user: CurrentUser) -> NotificationStatusRead:
    return NotificationStatusRead(
        smtp_configured=get_settings().smtp_configured,
        recipient=NotificationService.recipient_for(user),
    )


@router.get("/logs", response_model=Page[NotificationLogRead], summary="Alert delivery history")
def notification_logs(user: CurrentUser, db: DbSession, paging: Pagination) -> Page[NotificationLogRead]:
    items, total = NotificationRepository(db).list_for_user(
        user.id, page=paging.page, page_size=paging.page_size
    )
    return Page.build(
        [NotificationLogRead.model_validate(i) for i in items], total, paging.page, paging.page_size
    )


@router.post(
    "/test",
    response_model=TestNotificationResult,
    responses={429: {"model": ErrorResponse}},
    summary="Send a test email to yourself",
)
def send_test_notification(user: CurrentUser, db: DbSession) -> TestNotificationResult:
    enforce_rate_limit("test_email", f"user:{user.id}", 3, window_seconds=60)
    log = NotificationService(db).send_test(user)
    return TestNotificationResult(status=log.status, detail=log.error)
