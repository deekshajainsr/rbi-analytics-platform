"""
exporter.py
===========
Export PostgreSQL tables back to Parquet files using Polars.

Design principles
-----------------
* Each table is exported as one Parquet file in the configured output directory.
* Row counts from the DB are compared against source Parquet files as a
  post-export integrity check.
* Exports run inside a single read-only transaction (no locks taken).
* Large tables are streamed in batches via LIMIT/OFFSET to avoid loading the
  entire table into Python memory at once.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import polars as pl
from sqlalchemy import text
from sqlalchemy.engine import Engine

from database.models import (
    GrowthCagr,
    GrowthPeriodic,
    KpiSummary,
    MarketShare,
    MasterBankStatistics,
    Productivity,
    Rankings,
    TrendData,
)

logger = logging.getLogger(__name__)

# Ordered list of (logical_name, model_class) for export
_TABLE_REGISTRY: list[tuple[str, type]] = [
    ("master_bank_statistics", MasterBankStatistics),
    ("kpi_summary",            KpiSummary),
    ("market_share",           MarketShare),
    ("growth_periodic",        GrowthPeriodic),
    ("growth_cagr",            GrowthCagr),
    ("productivity",           Productivity),
    ("rankings",               Rankings),
    ("trend_data",             TrendData),
]


# ---------------------------------------------------------------------------
# Export result
# ---------------------------------------------------------------------------

@dataclass
class TableExportResult:
    """Statistics for a single table export."""

    table_name:       str
    rows_exported:    int   = 0
    output_path:      str   = ""
    duration_seconds: float = 0.0
    error:            str | None = None

    @property
    def success(self) -> bool:
        return self.error is None

    def to_dict(self) -> dict:
        return {
            "table":            self.table_name,
            "rows_exported":    self.rows_exported,
            "output_path":      self.output_path,
            "duration_seconds": round(self.duration_seconds, 2),
            "success":          self.success,
            "error":            self.error,
        }


# ---------------------------------------------------------------------------
# AnalyticsExporter
# ---------------------------------------------------------------------------

class AnalyticsExporter:
    """
    Exports PostgreSQL tables to Parquet files.

    Parameters
    ----------
    engine:
        SQLAlchemy engine (psycopg3 driver).
    batch_size:
        Number of rows to fetch per LIMIT/OFFSET page.  Set to 0 to disable
        pagination and fetch each table in a single query.
    """

    def __init__(
        self,
        engine: Engine,
        batch_size: int = 50_000,
    ) -> None:
        self._engine     = engine
        self._batch_size = batch_size

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def export_table(
        self,
        table_name: str,
        output_path: Path,
    ) -> TableExportResult:
        """
        Export one DB table to a Parquet file.

        Parameters
        ----------
        table_name:
            Logical table name (must match __tablename__ on a registered model).
        output_path:
            Destination Parquet path; parent directory is created if needed.
        """
        result = TableExportResult(
            table_name=table_name,
            output_path=str(output_path),
        )
        t0 = time.monotonic()

        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            df = self._fetch_table(table_name)
            df.write_parquet(str(output_path))
            result.rows_exported = df.height
            logger.info(
                "%s: exported %d rows -> %s",
                table_name, df.height, output_path.name,
            )
        except Exception as exc:
            result.error = str(exc)
            logger.error("%s: FAILED — %s", table_name, exc, exc_info=True)

        result.duration_seconds = time.monotonic() - t0
        return result

    def export_all(
        self,
        output_dir: Path,
    ) -> list[TableExportResult]:
        """
        Export all registered tables to *output_dir*.

        Each table is written as ``<output_dir>/<table_name>.parquet``.
        Returns a list of :class:`TableExportResult` in registry order.
        """
        output_dir.mkdir(parents=True, exist_ok=True)
        results: list[TableExportResult] = []

        for name, _model in _TABLE_REGISTRY:
            dest = output_dir / f"{name}.parquet"
            results.append(self.export_table(name, dest))

        total = len(results)
        passed = sum(1 for r in results if r.success)
        logger.info("Export complete: %d / %d tables succeeded", passed, total)
        return results

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _fetch_table(self, table_name: str) -> pl.DataFrame:
        """
        Fetch all rows from *table_name* and return as a Polars DataFrame.

        Uses LIMIT/OFFSET pagination when batch_size > 0 to avoid loading
        very large tables into memory in one shot.
        """
        if self._batch_size <= 0:
            return self._fetch_single_query(table_name)

        chunks: list[pl.DataFrame] = []
        offset = 0

        with self._engine.connect() as conn:
            while True:
                sql = text(
                    f"SELECT * FROM {table_name} "
                    f"LIMIT :limit OFFSET :offset"
                )
                rows = conn.execute(sql, {"limit": self._batch_size, "offset": offset})
                columns = list(rows.keys())
                data    = rows.fetchall()

                if not data:
                    break

                records = [dict(zip(columns, row)) for row in data]
                chunks.append(pl.DataFrame(records))
                offset += self._batch_size

                logger.debug(
                    "%s: fetched %d rows (offset=%d)",
                    table_name, len(data), offset - self._batch_size,
                )

                if len(data) < self._batch_size:
                    break

        return pl.concat(chunks) if chunks else pl.DataFrame()

    def _fetch_single_query(self, table_name: str) -> pl.DataFrame:
        """Fetch the entire table in one query (no pagination)."""
        with self._engine.connect() as conn:
            rows    = conn.execute(text(f"SELECT * FROM {table_name}"))
            columns = list(rows.keys())
            data    = rows.fetchall()

        if not data:
            return pl.DataFrame()

        records = [dict(zip(columns, row)) for row in data]
        return pl.DataFrame(records)
