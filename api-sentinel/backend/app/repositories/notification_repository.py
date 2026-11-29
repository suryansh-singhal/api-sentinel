from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import NotificationLog
from app.repositories.base import paginate_scalars


class NotificationRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, log: NotificationLog) -> NotificationLog:
        self.db.add(log)
        self.db.flush()
        return log

    def list_for_user(self, user_id: int, *, page: int, page_size: int) -> tuple[list[NotificationLog], int]:
        stmt = (
            select(NotificationLog)
            .where(NotificationLog.user_id == user_id)
            .order_by(NotificationLog.created_at.desc(), NotificationLog.id.desc())
        )
        return paginate_scalars(self.db, stmt, page, page_size)
