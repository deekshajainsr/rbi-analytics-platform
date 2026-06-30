"""
GET /banks          — paginated list of distinct banks
GET /banks/{name}   — time series for one bank from master_bank_statistics
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from api.dependencies import get_db
from api.query_helpers import paginate
from api.schemas import BankFilters, BankRow, BankSummary, Page, YearMonthFilters
from database.models import MasterBankStatistics

router = APIRouter(prefix="/banks", tags=["banks"])


@router.get("", response_model=Page[BankSummary], summary="List distinct banks")
def list_banks(
    filters: BankFilters = Depends(),
    db:      Session     = Depends(get_db),
):
    """
    Returns the unique bank directory — one row per bank using the most
    recently reported bank_name and bank_category.

    Filter by *category* to narrow to a bank segment.
    Use *bank* for a partial name search (case-insensitive).
    """
    # Build optional WHERE clauses
    conditions: list[str] = []
    params: dict = {}
    if filters.category:
        conditions.append("bank_category = :category")
        params["category"] = filters.category
    if filters.bank:
        conditions.append("standardized_bank_name ILIKE :bank")
        params["bank"] = f"%{filters.bank}%"

    where_sql = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    # DISTINCT ON (PostgreSQL) gives exactly one row per bank — the most recent
    data_sql = text(f"""
        SELECT DISTINCT ON (standardized_bank_name)
               standardized_bank_name, bank_name, bank_category
          FROM master_bank_statistics
         {where_sql}
         ORDER BY standardized_bank_name, year DESC, month DESC
         LIMIT :limit OFFSET :offset
    """)
    count_sql = text(f"""
        SELECT COUNT(*) FROM (
            SELECT DISTINCT ON (standardized_bank_name) standardized_bank_name
              FROM master_bank_statistics
             {where_sql}
             ORDER BY standardized_bank_name, year DESC, month DESC
        ) t
    """)

    total = db.scalar(count_sql, {**params}) or 0
    raw   = db.execute(data_sql, {**params, "limit": filters.limit, "offset": filters.offset}).all()

    data = [
        BankSummary(
            standardized_bank_name=r.standardized_bank_name,
            bank_name=r.bank_name,
            bank_category=r.bank_category,
        )
        for r in raw
    ]
    return Page(data=data, total=total, limit=filters.limit, offset=filters.offset)


@router.get(
    "/{bank_name}",
    response_model=Page[BankRow],
    summary="Time series for one bank",
)
def get_bank(
    bank_name: str,
    filters:   YearMonthFilters = Depends(),
    db:        Session          = Depends(get_db),
):
    """
    Returns all master-statistics rows for *bank_name* ordered by year, month.
    Apply *year* / *month* to narrow to a specific period.
    """
    stmt = select(MasterBankStatistics).where(
        MasterBankStatistics.standardized_bank_name == bank_name
    )
    if filters.year:
        stmt = stmt.where(MasterBankStatistics.year == filters.year)
    if filters.month:
        stmt = stmt.where(MasterBankStatistics.month == filters.month)

    rows, total = paginate(
        db, stmt, MasterBankStatistics,
        limit=filters.limit, offset=filters.offset,
        sort=filters.sort or "year",
    )
    if total == 0:
        raise HTTPException(status_code=404, detail=f"Bank '{bank_name}' not found.")

    return Page(
        data=[BankRow.model_validate(r) for r in rows],
        total=total,
        limit=filters.limit,
        offset=filters.offset,
    )
