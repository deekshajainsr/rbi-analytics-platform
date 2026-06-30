"""GET /health — liveness + database row counts."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.dependencies import get_db
from api.schemas import HealthResponse

router = APIRouter(tags=["health"])

_TABLES = [
    "master_bank_statistics",
    "kpi_summary",
    "market_share",
    "growth_periodic",
    "growth_cagr",
    "productivity",
    "rankings",
    "trend_data",
]


@router.get("/health", response_model=HealthResponse, summary="Liveness + DB row counts")
def health(db: Session = Depends(get_db)):
    counts: dict[str, int] = {}
    for table in _TABLES:
        try:
            counts[table] = db.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()
        except Exception:
            counts[table] = -1

    db_status = "connected" if all(v >= 0 for v in counts.values()) else "error"
    return HealthResponse(status="ok", database=db_status, tables=counts)
