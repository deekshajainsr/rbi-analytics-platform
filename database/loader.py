"""
loader.py
=========
Production-quality bulk loader: Parquet → PostgreSQL.

Design principles
-----------------
* Idempotent: INSERT … ON CONFLICT DO UPDATE — running twice produces the same result.
* Transactional: each table load is one transaction; a failure rolls back only that table.
* Batch: rows are sent in configurable-size batches, never one-by-one.
* Progress: progress is logged every N rows during load.
* Typed: Polars columns are mapped to model columns; extra parquet columns are ignored.

NULL coercion for composite PKs
---------------------------------
PostgreSQL treats NULL ≠ NULL in unique constraints.  For columns that are
part of the primary key and may be NULL in the Parquet, the loader fills
them with an empty-string sentinel ('') before insert.  See NULL_COERCE map.
"""

from __future__ import annotations

import datetime
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import polars as pl
from sqlalchemy import inspect, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Engine

from database.base import Base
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

# ---------------------------------------------------------------------------
# Table manifest — maps logical table to its source parquet and load rules
# ---------------------------------------------------------------------------

@dataclass
class TableManifest:
    """Descriptor for one Parquet → DB load operation."""

    name:            str           # logical name used in CLI / report
    model_class:     type          # SQLAlchemy ORM model
    parquet_path:    Path          # absolute path to source Parquet
    pk_columns:      list[str]     # PK column names (for ON CONFLICT clause)
    filter_col:      str | None    # filter Polars DataFrame on this column…
    filter_val:      str | None    # …keeping only rows where col == val
    null_coerce:     dict[str, str]  # {col: replacement} before insert
    skip_null_pk:    list[str]     # skip rows where any of these PK cols are null


def build_manifest(data_dir: Path) -> list[TableManifest]:
    """
    Build the ordered list of TableManifest entries.

    *data_dir* should be the project ``data/`` directory.
    """
    master_path    = data_dir / "master"   / "master_bank_statistics.parquet"
    analytics_path = data_dir / "analytics"
    growth_path    = analytics_path / "growth_metrics.parquet"

    return [
        TableManifest(
            name="master_bank_statistics",
            model_class=MasterBankStatistics,
            parquet_path=master_path,
            pk_columns=["year", "month", "standardized_bank_name"],
            filter_col="row_type", filter_val="bank",
            null_coerce={},
            skip_null_pk=["standardized_bank_name"],
        ),
        TableManifest(
            name="kpi_summary",
            model_class=KpiSummary,
            parquet_path=analytics_path / "kpi_summary.parquet",
            pk_columns=["year", "month", "granularity", "bank_category"],
            filter_col=None, filter_val=None,
            null_coerce={"bank_category": ""},   # '' for system-level rows
            skip_null_pk=[],
        ),
        TableManifest(
            name="market_share",
            model_class=MarketShare,
            parquet_path=analytics_path / "market_share.parquet",
            pk_columns=["year", "month", "standardized_bank_name"],
            filter_col=None, filter_val=None,
            null_coerce={},
            skip_null_pk=["standardized_bank_name"],
        ),
        TableManifest(
            name="growth_periodic",
            model_class=GrowthPeriodic,
            parquet_path=growth_path,
            pk_columns=["year", "month", "standardized_bank_name"],
            filter_col="growth_type", filter_val="periodic",
            null_coerce={},
            skip_null_pk=["standardized_bank_name"],
        ),
        TableManifest(
            name="growth_cagr",
            model_class=GrowthCagr,
            parquet_path=growth_path,
            pk_columns=["standardized_bank_name", "metric"],
            filter_col="growth_type", filter_val="cagr",
            null_coerce={},
            skip_null_pk=["standardized_bank_name", "metric"],
        ),
        TableManifest(
            name="productivity",
            model_class=Productivity,
            parquet_path=analytics_path / "productivity.parquet",
            pk_columns=["year", "month", "standardized_bank_name"],
            filter_col=None, filter_val=None,
            null_coerce={},
            skip_null_pk=["standardized_bank_name"],
        ),
        TableManifest(
            name="rankings",
            model_class=Rankings,
            parquet_path=analytics_path / "rankings.parquet",
            pk_columns=["ranking_type", "rank_type", "year", "month", "metric", "rank"],
            filter_col=None, filter_val=None,
            null_coerce={"rank_type": ""},      # '' for fastest_growing rows
            skip_null_pk=[],
        ),
        TableManifest(
            name="trend_data",
            model_class=TrendData,
            parquet_path=analytics_path / "trend_data.parquet",
            pk_columns=["scope", "year", "month", "metric",
                        "standardized_bank_name", "bank_category"],
            filter_col=None, filter_val=None,
            null_coerce={
                "standardized_bank_name": "",   # '' for system/category rows
                "bank_category":          "",   # '' for system/bank rows
            },
            skip_null_pk=[],
        ),
    ]


# ---------------------------------------------------------------------------
# Load result
# ---------------------------------------------------------------------------

@dataclass
class TableLoadResult:
    """Statistics for a single table load."""

    table_name:        str
    parquet_rows:      int  = 0
    rows_skipped:      int  = 0
    rows_attempted:    int  = 0
    rows_upserted:     int  = 0
    db_count_after:    int  = 0
    duration_seconds:  float = 0.0
    passed_validation: bool  = True
    error:             str | None = None

    def to_dict(self) -> dict:
        return {
            "table":              self.table_name,
            "parquet_rows":       self.parquet_rows,
            "rows_skipped":       self.rows_skipped,
            "rows_attempted":     self.rows_attempted,
            "rows_upserted":      self.rows_upserted,
            "db_count_after":     self.db_count_after,
            "duration_seconds":   round(self.duration_seconds, 2),
            "validation":         "PASS" if self.passed_validation else "FAIL",
            "error":              self.error,
        }


# ---------------------------------------------------------------------------
# BulkLoader
# ---------------------------------------------------------------------------

class BulkLoader:
    """
    Loads Parquet files into PostgreSQL tables using batched upserts.

    Parameters
    ----------
    engine:
        SQLAlchemy engine (psycopg3 driver).
    batch_size:
        Number of rows per executemany call.
    log_progress_every:
        Log a progress message every N rows.
    """

    def __init__(
        self,
        engine: Engine,
        batch_size: int = 5000,
        log_progress_every: int = 10_000,
    ) -> None:
        self._engine             = engine
        self._batch_size         = batch_size
        self._log_progress_every = log_progress_every

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def load_table(
        self,
        manifest: TableManifest,
        truncate: bool = False,
    ) -> TableLoadResult:
        """
        Load one Parquet file into one DB table.

        Returns a :class:`TableLoadResult` with counts and validation status.
        All DB writes are wrapped in a single transaction; any exception
        rolls back only this table.
        """
        result = TableLoadResult(table_name=manifest.name)
        t0 = time.monotonic()

        try:
            df = self._read_and_prepare(manifest, result)
            if df is None:
                result.duration_seconds = time.monotonic() - t0
                return result

            with self._engine.begin() as conn:
                if truncate:
                    self._truncate(conn, manifest.model_class)

                rows_upserted = self._upsert_batches(conn, manifest, df, result)
                result.rows_upserted  = rows_upserted
                result.db_count_after = self._count_rows(conn, manifest.model_class)

            # Post-load validation: Parquet attempted rows == DB count?
            # Note: DB count may be larger if prior runs loaded rows that
            # are not in the current Parquet (e.g. after filtering changes).
            result.passed_validation = (
                result.db_count_after >= result.rows_attempted
            )
            if not result.passed_validation:
                logger.warning(
                    "%s: DB count (%d) < rows attempted (%d) — some rows may not have loaded",
                    manifest.name, result.db_count_after, result.rows_attempted,
                )

        except Exception as exc:
            result.error = str(exc)
            result.passed_validation = False
            logger.error("%s: FAILED — %s", manifest.name, exc, exc_info=True)

        result.duration_seconds = time.monotonic() - t0
        return result

    def create_schema(self) -> None:
        """Create all tables (no-op if they already exist)."""
        Base.metadata.create_all(self._engine)
        logger.info("Schema created (all tables)")

    def drop_schema(self) -> None:
        """Drop all tables (cascade)."""
        Base.metadata.drop_all(self._engine)
        logger.info("Schema dropped (all tables)")

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _read_and_prepare(
        self,
        manifest: TableManifest,
        result: TableLoadResult,
    ) -> pl.DataFrame | None:
        """
        Read the Parquet, apply filtering, null coercion, column selection,
        and skip-null-PK logic.  Returns None on empty result.
        """
        if not manifest.parquet_path.exists():
            result.error = f"Parquet not found: {manifest.parquet_path}"
            result.passed_validation = False
            logger.error("%s: %s", manifest.name, result.error)
            return None

        df = pl.read_parquet(str(manifest.parquet_path))
        result.parquet_rows = df.height
        logger.info("%s: read %d rows from %s",
                    manifest.name, df.height, manifest.parquet_path.name)

        # Apply row filter (e.g. row_type=='bank', growth_type=='periodic')
        if manifest.filter_col and manifest.filter_val is not None:
            df = df.filter(pl.col(manifest.filter_col) == manifest.filter_val)
            logger.debug("%s: %d rows after filter %s=%r",
                         manifest.name, df.height,
                         manifest.filter_col, manifest.filter_val)

        # Coerce null PK columns to sentinel values
        coerce_exprs = []
        for col, replacement in manifest.null_coerce.items():
            if col in df.columns:
                coerce_exprs.append(
                    pl.col(col).fill_null(replacement).alias(col)
                )
        if coerce_exprs:
            df = df.with_columns(coerce_exprs)

        # Skip rows where required PK columns are null
        n_before = df.height
        for pk_col in manifest.skip_null_pk:
            if pk_col in df.columns:
                df = df.filter(pl.col(pk_col).is_not_null())
        skipped = n_before - df.height
        if skipped:
            logger.warning("%s: skipped %d row(s) with null PK columns",
                           manifest.name, skipped)
        result.rows_skipped = skipped

        if df.height == 0:
            logger.warning("%s: no rows to load after filtering", manifest.name)
            return None

        # Select only columns that exist in the ORM model
        model_cols = self._model_columns(manifest.model_class)
        available  = [c for c in df.columns if c in model_cols]
        df = df.select(available)

        result.rows_attempted = df.height
        return df

    def _upsert_batches(
        self,
        conn,
        manifest: TableManifest,
        df: pl.DataFrame,
        result: TableLoadResult,
    ) -> int:
        """
        Send *df* to PostgreSQL in batches using INSERT … ON CONFLICT DO UPDATE.
        Returns total affected row count.
        """
        table   = manifest.model_class.__table__
        pk_cols = manifest.pk_columns
        total_upserted = 0
        total_rows = df.height

        # PostgreSQL caps bound parameters at 65535 per query.
        # Cap batch size so that rows × columns never exceeds that limit.
        n_cols = len(df.columns)
        max_rows_per_batch = max(1, 65535 // n_cols)
        effective_batch = min(self._batch_size, max_rows_per_batch)
        if effective_batch < self._batch_size:
            logger.debug(
                "%s: batch size capped %d -> %d (%d cols × %d rows = %d params)",
                manifest.name, self._batch_size, effective_batch,
                n_cols, effective_batch, n_cols * effective_batch,
            )

        for batch_start in range(0, total_rows, effective_batch):
            batch_df    = df.slice(batch_start, effective_batch)
            records     = self._df_to_records(batch_df)

            stmt = pg_insert(table).values(records)

            # ON CONFLICT: update every non-PK column
            update_cols = {
                c.name: stmt.excluded[c.name]
                for c in table.columns
                if c.name not in pk_cols
            }
            if update_cols:
                stmt = stmt.on_conflict_do_update(
                    index_elements=pk_cols,
                    set_=update_cols,
                )
            else:
                stmt = stmt.on_conflict_do_nothing(index_elements=pk_cols)

            cursor = conn.execute(stmt)
            total_upserted += cursor.rowcount if cursor.rowcount >= 0 else len(records)

            rows_done = min(batch_start + effective_batch, total_rows)
            if rows_done % self._log_progress_every < effective_batch or rows_done == total_rows:
                logger.info("%s: %d / %d rows upserted",
                            manifest.name, rows_done, total_rows)

        return total_upserted

    @staticmethod
    def _df_to_records(df: pl.DataFrame) -> list[dict[str, Any]]:
        """
        Convert a Polars DataFrame to a list of plain Python dicts.

        Polars ``to_dicts()`` converts:
          Int16/Int64  → int
          Float64      → float
          Utf8         → str
          Date         → datetime.date   (accepted by psycopg3 as DATE)
          None         → None
        """
        return df.to_dicts()

    @staticmethod
    def _model_columns(model_class: type) -> set[str]:
        """Return the set of column names defined on a SQLAlchemy ORM model."""
        return {c.name for c in model_class.__table__.columns}

    @staticmethod
    def _truncate(conn, model_class: type) -> None:
        """TRUNCATE the table (within the current transaction)."""
        table_name = model_class.__tablename__
        conn.execute(text(f"TRUNCATE TABLE {table_name} RESTART IDENTITY CASCADE"))
        logger.info("Truncated table: %s", table_name)

    @staticmethod
    def _count_rows(conn, model_class: type) -> int:
        """Return the current row count of the table."""
        table_name = model_class.__tablename__
        result = conn.execute(text(f"SELECT COUNT(*) FROM {table_name}"))
        return result.scalar()
