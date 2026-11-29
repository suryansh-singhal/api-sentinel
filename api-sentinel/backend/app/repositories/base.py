"""Shared repository helpers."""

from __future__ import annotations

from typing import Any

from sqlalchemy import ColumnElement, Select, asc, desc, func, select
from sqlalchemy.orm import Session


def escape_like(value: str) -> str:
    """Escape LIKE wildcards so user input is matched literally (use ``escape='\\\\'``)."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def order_by_clause(column: ColumnElement[Any], order: str) -> ColumnElement[Any]:
    return desc(column) if order == "desc" else asc(column)


def count_rows(db: Session, stmt: Select[Any]) -> int:
    return db.execute(select(func.count()).select_from(stmt.order_by(None).subquery())).scalar_one()


def paginate_scalars(db: Session, stmt: Select[Any], page: int, page_size: int) -> tuple[list[Any], int]:
    """Run ``stmt`` (single ORM entity) with offset pagination; return ``(items, total)``."""
    total = count_rows(db, stmt)
    items = db.execute(stmt.limit(page_size).offset((page - 1) * page_size)).scalars().all()
    return list(items), total


def paginate_rows(db: Session, stmt: Select[Any], page: int, page_size: int) -> tuple[list[Any], int]:
    """Like :func:`paginate_scalars` but for multi-column selects (returns ``Row`` objects)."""
    total = count_rows(db, stmt)
    rows = db.execute(stmt.limit(page_size).offset((page - 1) * page_size)).all()
    return list(rows), total
