"""GET /trends — long-format tidy time series (system / category / bank scopes)."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.dependencies import get_db
from api.query_helpers import paginate
from api.schemas import Page, TrendRow
from database.models import TrendData

router = APIRouter(prefix="/trends", tags=["trends"])


class TrendFilters:
    def __init__(
        self,
        scope:    Optional[str] = Query(None, description="'system', 'category', or 'bank'"),
        metric:   Optional[str] = Query(None, description="Metric name, e.g. total_txn_vol"),
        year:     Optional[int] = Query(None, ge=2000, le=2100),
        month:    Optional[int] = Query(None, ge=1, le=12),
        bank:     Optional[str] = Query(None, description="standardized_bank_name (scope=bank only)"),
        category: Optional[str] = Query(None, description="bank_category (scope=category only)"),
        limit:    int           = Query(200, ge=1, le=5000),
        offset:   int           = Query(0, ge=0),
        sort:     Optional[str] = Query(None),
    ):
        self.scope    = scope
        self.metric   = metric
        self.year     = year
        self.month    = month
        self.bank     = bank
        self.category = category
        self.limit    = limit
        self.offset   = offset
        self.sort     = sort


@router.get("", response_model=Page[TrendRow], summary="Time-series trend data")
def get_trends(
    filters: TrendFilters = Depends(),
    db:      Session      = Depends(get_db),
):
    """
    Returns long-format time series suitable for charting.

    Each row is one (scope, metric, bank/category, year, month) observation.

    **scope** values:
    - `system` — whole-market metric value per month
    - `category` — metric value per bank category per month
    - `bank` — metric value per individual bank per month

    Tip: filter by `scope=bank&bank=SBI&metric=total_txn_vol` to get SBI's
    transaction volume time series.
    """
    stmt = select(TrendData)
    if filters.scope:
        stmt = stmt.where(TrendData.scope == filters.scope)
    if filters.metric:
        stmt = stmt.where(TrendData.metric == filters.metric)
    if filters.year:
        stmt = stmt.where(TrendData.year == filters.year)
    if filters.month:
        stmt = stmt.where(TrendData.month == filters.month)
    if filters.bank:
        stmt = stmt.where(TrendData.standardized_bank_name == filters.bank)
    if filters.category:
        stmt = stmt.where(TrendData.bank_category == filters.category)

    rows, total = paginate(
        db, stmt, TrendData,
        limit=filters.limit, offset=filters.offset,
        sort=filters.sort or "year",
    )
    return Page(
        data=[TrendRow.model_validate(r) for r in rows],
        total=total, limit=filters.limit, offset=filters.offset,
    )
