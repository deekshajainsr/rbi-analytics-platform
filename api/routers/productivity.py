"""GET /productivity — per-terminal and per-card productivity ratios."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.dependencies import get_db
from api.query_helpers import paginate
from api.schemas import BankFilters, Page, ProductivityRow
from database.models import Productivity

router = APIRouter(prefix="/productivity", tags=["productivity"])


@router.get("", response_model=Page[ProductivityRow], summary="Bank productivity ratios")
def get_productivity(
    filters: BankFilters = Depends(),
    db:      Session     = Depends(get_db),
):
    """
    Returns per-terminal and per-card productivity metrics per bank per month.

    Examples: transactions per ATM, cards per POS, average transaction value.
    """
    stmt = select(Productivity)
    if filters.year:
        stmt = stmt.where(Productivity.year == filters.year)
    if filters.month:
        stmt = stmt.where(Productivity.month == filters.month)
    if filters.category:
        stmt = stmt.where(Productivity.bank_category == filters.category)
    if filters.bank:
        stmt = stmt.where(Productivity.standardized_bank_name == filters.bank)

    rows, total = paginate(
        db, stmt, Productivity,
        limit=filters.limit, offset=filters.offset,
        sort=filters.sort or "year",
    )
    return Page(
        data=[ProductivityRow.model_validate(r) for r in rows],
        total=total, limit=filters.limit, offset=filters.offset,
    )
