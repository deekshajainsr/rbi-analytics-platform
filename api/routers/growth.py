"""
GET /growth — MoM/YoY/rolling growth (periodic) or CAGR per bank.

Query param `type` selects the sub-table:
  periodic  (default) — GrowthPeriodic: year/month/bank rows with mom/yoy/roll3
  cagr                — GrowthCagr:     one row per bank per metric
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.dependencies import get_db
from api.query_helpers import paginate
from api.schemas import GrowthCagrRow, GrowthPeriodicRow, Page
from database.models import GrowthCagr, GrowthPeriodic

router = APIRouter(prefix="/growth", tags=["growth"])


class GrowthFilters:
    def __init__(
        self,
        type:     str           = Query("periodic", description="'periodic' (MoM/YoY) or 'cagr'"),
        year:     Optional[int] = Query(None, ge=2000, le=2100),
        month:    Optional[int] = Query(None, ge=1, le=12),
        category: Optional[str] = Query(None),
        bank:     Optional[str] = Query(None, description="standardized_bank_name"),
        metric:   Optional[str] = Query(None, description="Metric name (cagr only)"),
        limit:    int           = Query(100, ge=1, le=5000),
        offset:   int           = Query(0, ge=0),
        sort:     Optional[str] = Query(None),
    ):
        self.type     = type
        self.year     = year
        self.month    = month
        self.category = category
        self.bank     = bank
        self.metric   = metric
        self.limit    = limit
        self.offset   = offset
        self.sort     = sort


@router.get(
    "",
    summary="Growth data — periodic (MoM/YoY) or CAGR",
)
def get_growth(filters: GrowthFilters = Depends(), db: Session = Depends(get_db)):
    """
    **type=periodic** (default): MoM %, YoY %, and rolling-3 averages per bank per month.

    **type=cagr**: Compound Annual Growth Rate per bank per metric (first→last data point).
    CAGR rows use *bank* and *metric* filters; *year*/*month* are ignored.
    """
    if filters.type == "cagr":
        return _cagr(filters, db)
    if filters.type == "periodic":
        return _periodic(filters, db)
    raise HTTPException(status_code=400, detail="type must be 'periodic' or 'cagr'")


def _periodic(filters: GrowthFilters, db: Session) -> Page[GrowthPeriodicRow]:
    stmt = select(GrowthPeriodic)
    if filters.year:
        stmt = stmt.where(GrowthPeriodic.year == filters.year)
    if filters.month:
        stmt = stmt.where(GrowthPeriodic.month == filters.month)
    if filters.category:
        stmt = stmt.where(GrowthPeriodic.bank_category == filters.category)
    if filters.bank:
        stmt = stmt.where(GrowthPeriodic.standardized_bank_name == filters.bank)

    rows, total = paginate(
        db, stmt, GrowthPeriodic,
        limit=filters.limit, offset=filters.offset,
        sort=filters.sort or "year",
    )
    return Page(
        data=[GrowthPeriodicRow.model_validate(r) for r in rows],
        total=total, limit=filters.limit, offset=filters.offset,
    )


def _cagr(filters: GrowthFilters, db: Session) -> Page[GrowthCagrRow]:
    stmt = select(GrowthCagr)
    if filters.bank:
        stmt = stmt.where(GrowthCagr.standardized_bank_name == filters.bank)
    if filters.metric:
        stmt = stmt.where(GrowthCagr.metric == filters.metric)

    rows, total = paginate(
        db, stmt, GrowthCagr,
        limit=filters.limit, offset=filters.offset,
        sort=filters.sort or "standardized_bank_name",
    )
    return Page(
        data=[GrowthCagrRow.model_validate(r) for r in rows],
        total=total, limit=filters.limit, offset=filters.offset,
    )
