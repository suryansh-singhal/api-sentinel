from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import CheckResult
from app.repositories.base import order_by_clause, paginate_scalars

SORT_COLUMNS = {
    "checked_at": CheckResult.checked_at,
    "response_time_ms": CheckResult.response_time_ms,
    "status_code": CheckResult.status_code,
}


class ResultRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, result: CheckResult) -> CheckResult:
        self.db.add(result)
        self.db.flush()
        return result

    def list_for_endpoint(
        self,
        endpoint_id: int,
        *,
        success: bool | None,
        status_code: int | None,
        date_from: datetime | None,
        date_to: datetime | None,
        sort_by: str,
        order: str,
        page: int,
        page_size: int,
    ) -> tuple[list[CheckResult], int]:
        stmt = select(CheckResult).where(CheckResult.endpoint_id == endpoint_id)
        if success is not None:
            stmt = stmt.where(CheckResult.success.is_(success))
        if status_code is not None:
            stmt = stmt.where(CheckResult.status_code == status_code)
        if date_from is not None:
            stmt = stmt.where(CheckResult.checked_at >= date_from)
        if date_to is not None:
            stmt = stmt.where(CheckResult.checked_at <= date_to)
        column = SORT_COLUMNS.get(sort_by, CheckResult.checked_at)
        stmt = stmt.order_by(order_by_clause(column, order), CheckResult.id.desc())
        return paginate_scalars(self.db, stmt, page, page_size)

    def purge_before(self, cutoff: datetime) -> int:
        result = self.db.execute(delete(CheckResult).where(CheckResult.checked_at < cutoff))
        return int(result.rowcount or 0)
