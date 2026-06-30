"""GET /market-share — per-bank market share percentages."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.dependencies import get_db
from api.query_helpers import paginate
from api.schemas import BankFilters, MarketShareRow, Page
from database.models import MarketShare

router = APIRouter(prefix="/market-share", tags=["market-share"])


@router.get("", response_model=Page[MarketShareRow], summary="Per-bank market share")
def get_market_share(
    filters: BankFilters = Depends(),
    db:      Session     = Depends(get_db),
):
    """
    Returns market share percentages (0–100) for each bank per month.

    All share columns sum to ~100% across banks for each metric per month.
    """
    stmt = select(MarketShare)
    if filters.year:
        stmt = stmt.where(MarketShare.year == filters.year)
    if filters.month:
        stmt = stmt.where(MarketShare.month == filters.month)
    if filters.category:
        stmt = stmt.where(MarketShare.bank_category == filters.category)
    if filters.bank:
        stmt = stmt.where(MarketShare.standardized_bank_name == filters.bank)

    rows, total = paginate(
        db, stmt, MarketShare,
        limit=filters.limit, offset=filters.offset,
        sort=filters.sort or "year",
    )
    return Page(
        data=[MarketShareRow.model_validate(r) for r in rows],
        total=total, limit=filters.limit, offset=filters.offset,
    )
