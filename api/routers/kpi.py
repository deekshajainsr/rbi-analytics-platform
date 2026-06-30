"""GET /kpi — system-level and category-level monthly KPIs."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.dependencies import get_db
from api.query_helpers import paginate
from api.schemas import KpiRow, Page
from database.models import KpiSummary

router = APIRouter(prefix="/kpi", tags=["kpi"])


class KpiFilters:
    def __init__(
        self,
        year:        Optional[int] = Query(None, ge=2000, le=2100),
        month:       Optional[int] = Query(None, ge=1, le=12),
        granularity: Optional[str] = Query(None, description="'system' or 'category'"),
        category:    Optional[str] = Query(None, description="Filter by bank_category (for granularity=category rows)"),
        limit:       int           = Query(100, ge=1, le=5000),
        offset:      int           = Query(0, ge=0),
        sort:        Optional[str] = Query(None),
    ):
        self.year        = year
        self.month       = month
        self.granularity = granularity
        self.category    = category
        self.limit       = limit
        self.offset      = offset
        self.sort        = sort


@router.get("", response_model=Page[KpiRow], summary="Monthly KPI summary")
def get_kpi(filters: KpiFilters = Depends(), db: Session = Depends(get_db)):
    """
    Returns aggregated KPIs.

    - **granularity=system** — whole-market totals (bank_category = '')
    - **granularity=category** — per-category breakdowns
    - **category** — further filter to one category name
    """
    stmt = select(KpiSummary)
    if filters.year:
        stmt = stmt.where(KpiSummary.year == filters.year)
    if filters.month:
        stmt = stmt.where(KpiSummary.month == filters.month)
    if filters.granularity:
        stmt = stmt.where(KpiSummary.granularity == filters.granularity)
    if filters.category:
        stmt = stmt.where(KpiSummary.bank_category == filters.category)

    rows, total = paginate(
        db, stmt, KpiSummary,
        limit=filters.limit, offset=filters.offset,
        sort=filters.sort or "year",
    )
    return Page(
        data=[KpiRow.model_validate(r) for r in rows],
        total=total, limit=filters.limit, offset=filters.offset,
    )
