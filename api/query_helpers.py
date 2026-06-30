"""
query_helpers.py
================
Shared SQLAlchemy query utilities used by every router.
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import Select, asc, desc, func, select
from sqlalchemy.orm import Session


def apply_sort(stmt: Select, model: type, sort: str | None) -> Select:
    """
    Append ORDER BY to *stmt* based on the sort string.

    *sort* may be a bare column name (ascending) or prefixed with '-'
    (descending).  Raises HTTP 400 for unknown column names.
    """
    if not sort:
        return stmt
    descending = sort.startswith("-")
    col_name   = sort.lstrip("-")
    col        = getattr(model, col_name, None)
    if col is None:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot sort by '{col_name}': column does not exist on this table.",
        )
    return stmt.order_by(desc(col) if descending else asc(col))


def paginate(
    db: Session,
    stmt: Select,
    model: type,
    limit: int,
    offset: int,
    sort: str | None,
) -> tuple[list[Any], int]:
    """
    Count + fetch with sort and pagination applied.

    Returns (rows, total_count).
    """
    count_stmt = select(func.count()).select_from(stmt.subquery())
    total      = db.scalar(count_stmt) or 0

    stmt = apply_sort(stmt, model, sort)
    rows = db.scalars(stmt.offset(offset).limit(limit)).all()
    return list(rows), total
