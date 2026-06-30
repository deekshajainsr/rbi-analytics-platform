"""GET /rankings — top/bottom/fastest-growing bank rankings."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.dependencies import get_db
from api.query_helpers import paginate
from api.schemas import Page, RankingRow
from database.models import Rankings

router = APIRouter(prefix="/rankings", tags=["rankings"])


class RankingFilters:
    def __init__(
        self,
        ranking_type: Optional[str] = Query(
            None,
            description="'monthly', 'latest', or 'fastest_growing'",
        ),
        rank_type: Optional[str] = Query(
            None,
            description="'top' or 'bottom' (for top_bottom / latest_snapshot). Leave blank for fastest_growing.",
        ),
        year:   Optional[int] = Query(None, ge=2000, le=2100),
        month:  Optional[int] = Query(None, ge=1, le=12),
        metric: Optional[str] = Query(None, description="Metric name, e.g. total_txn_vol"),
        bank:   Optional[str] = Query(None, description="Filter by standardized_bank_name"),
        limit:  int           = Query(50, ge=1, le=1000),
        offset: int           = Query(0, ge=0),
        sort:   Optional[str] = Query(None),
    ):
        self.ranking_type = ranking_type
        self.rank_type    = rank_type
        self.year         = year
        self.month        = month
        self.metric       = metric
        self.bank         = bank
        self.limit        = limit
        self.offset       = offset
        self.sort         = sort


@router.get("", response_model=Page[RankingRow], summary="Bank rankings")
def get_rankings(
    filters: RankingFilters = Depends(),
    db:      Session        = Depends(get_db),
):
    """
    Returns bank rankings with optional filters.

    **ranking_type** values:
    - `monthly` — top-10 and bottom-10 per metric per month
    - `latest` — ranked list as of the most recent data month
    - `fastest_growing` — banks with highest YoY growth

    **rank_type**: `top` or `bottom` (not applicable for fastest_growing).

    Default sort is by `rank` ascending.
    """
    stmt = select(Rankings)
    if filters.ranking_type:
        stmt = stmt.where(Rankings.ranking_type == filters.ranking_type)
    if filters.rank_type is not None:
        stmt = stmt.where(Rankings.rank_type == filters.rank_type)
    if filters.year:
        stmt = stmt.where(Rankings.year == filters.year)
    if filters.month:
        stmt = stmt.where(Rankings.month == filters.month)
    if filters.metric:
        stmt = stmt.where(Rankings.metric == filters.metric)
    if filters.bank:
        stmt = stmt.where(Rankings.standardized_bank_name == filters.bank)

    rows, total = paginate(
        db, stmt, Rankings,
        limit=filters.limit, offset=filters.offset,
        sort=filters.sort or "rank",
    )
    return Page(
        data=[RankingRow.model_validate(r) for r in rows],
        total=total, limit=filters.limit, offset=filters.offset,
    )
