from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.repositories.endpoint_repository import EndpointRepository
from app.repositories.result_repository import ResultRepository
from app.schemas.check_result import CheckResultRead
from app.schemas.common import Page


class ResultService:
    def __init__(self, db: Session) -> None:
        self.endpoints = EndpointRepository(db)
        self.results = ResultRepository(db)

    def list_page(
        self,
        user_id: int,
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
    ) -> Page[CheckResultRead]:
        if self.endpoints.get_for_user(user_id, endpoint_id) is None:
            raise NotFoundError("Endpoint not found")
        items, total = self.results.list_for_endpoint(
            endpoint_id,
            success=success,
            status_code=status_code,
            date_from=date_from,
            date_to=date_to,
            sort_by=sort_by,
            order=order,
            page=page,
            page_size=page_size,
        )
        return Page.build([CheckResultRead.model_validate(i) for i in items], total, page, page_size)
