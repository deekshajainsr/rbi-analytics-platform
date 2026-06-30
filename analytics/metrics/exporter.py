"""
exporter.py
===========
Writes all analytics output DataFrames to data/analytics/ as Parquet files.

Output files
------------
kpi_summary.parquet
market_share.parquet
growth_metrics.parquet
productivity.parquet
rankings.parquet
trend_data.parquet
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl

logger = logging.getLogger(__name__)

# (logical_name, filename)
_OUTPUT_FILES: tuple[tuple[str, str], ...] = (
    ("kpi_monthly",      "kpi_summary.parquet"),
    ("kpi_by_category",  "kpi_summary.parquet"),   # merged into one file below
    ("market_share",     "market_share.parquet"),
    ("growth_periodic",  "growth_metrics.parquet"),
    ("growth_cagr",      "growth_metrics.parquet"), # merged
    ("productivity",     "productivity.parquet"),
    ("top_bottom",       "rankings.parquet"),
    ("latest_snapshot",  "rankings.parquet"),       # merged
    ("fastest_growing",  "rankings.parquet"),       # merged
    ("system_trends",    "trend_data.parquet"),
    ("category_trends",  "trend_data.parquet"),     # merged
    ("bank_trends",      "trend_data.parquet"),     # merged
)


@dataclass
class AnalyticsExportResult:
    """Summary of exported analytics files."""

    output_dir: Path = field(default_factory=Path)
    files_written: list[str] = field(default_factory=list)
    file_sizes: dict[str, int] = field(default_factory=dict)
    row_counts: dict[str, int] = field(default_factory=dict)
    total_bytes: int = 0


class AnalyticsExporter:
    """
    Collects analytics DataFrames and writes them to Parquet.

    Design note: multiple logical frames that share the same output file
    (e.g. kpi_monthly + kpi_by_category → kpi_summary.parquet) are
    written as separate frames with a discriminator column added when needed.

    Parameters
    ----------
    output_dir:
        Target directory (created if absent).
    """

    def __init__(self, output_dir: Path) -> None:
        self._output_dir = output_dir

    def export(
        self,
        *,
        kpi_monthly: pl.DataFrame,
        kpi_by_category: pl.DataFrame,
        market_share: pl.DataFrame,
        growth_periodic: pl.DataFrame,
        growth_cagr: pl.DataFrame,
        productivity: pl.DataFrame,
        top_bottom: pl.DataFrame,
        latest_snapshot: pl.DataFrame,
        fastest_growing: pl.DataFrame,
        system_trends: pl.DataFrame,
        category_trends: pl.DataFrame,
        bank_trends: pl.DataFrame,
    ) -> AnalyticsExportResult:
        self._output_dir.mkdir(parents=True, exist_ok=True)
        result = AnalyticsExportResult(output_dir=self._output_dir)

        self._write(
            result,
            "kpi_summary.parquet",
            self._merge_kpi(kpi_monthly, kpi_by_category),
        )
        self._write(result, "market_share.parquet", market_share)
        self._write(
            result,
            "growth_metrics.parquet",
            self._merge_growth(growth_periodic, growth_cagr),
        )
        self._write(result, "productivity.parquet", productivity)
        self._write(
            result,
            "rankings.parquet",
            self._merge_rankings(top_bottom, latest_snapshot, fastest_growing),
        )
        self._write(
            result,
            "trend_data.parquet",
            self._merge_trends(system_trends, category_trends, bank_trends),
        )

        result.total_bytes = sum(result.file_sizes.values())
        return result

    # ------------------------------------------------------------------
    # Merge helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _merge_kpi(
        monthly: pl.DataFrame, by_category: pl.DataFrame
    ) -> pl.DataFrame:
        """Add 'granularity' discriminator column and stack."""
        frames: list[pl.DataFrame] = []
        if monthly.height > 0:
            frames.append(monthly.with_columns(pl.lit("system").alias("granularity")))
        if by_category.height > 0:
            frames.append(by_category.with_columns(pl.lit("category").alias("granularity")))
        if not frames:
            return pl.DataFrame()
        return pl.concat(frames, how="diagonal_relaxed")

    @staticmethod
    def _merge_growth(
        periodic: pl.DataFrame, cagr: pl.DataFrame
    ) -> pl.DataFrame:
        """Write periodic and CAGR as two separately tagged frames stacked."""
        frames: list[pl.DataFrame] = []
        if periodic.height > 0:
            frames.append(periodic.with_columns(pl.lit("periodic").alias("growth_type")))
        if cagr.height > 0:
            frames.append(cagr.with_columns(pl.lit("cagr").alias("growth_type")))
        if not frames:
            return pl.DataFrame()
        return pl.concat(frames, how="diagonal_relaxed")

    @staticmethod
    def _merge_rankings(
        top_bottom: pl.DataFrame,
        latest_snapshot: pl.DataFrame,
        fastest_growing: pl.DataFrame,
    ) -> pl.DataFrame:
        frames: list[pl.DataFrame] = []
        if top_bottom.height > 0:
            frames.append(top_bottom.with_columns(pl.lit("monthly").alias("ranking_type")))
        if latest_snapshot.height > 0:
            frames.append(latest_snapshot.with_columns(pl.lit("latest").alias("ranking_type")))
        if fastest_growing.height > 0:
            frames.append(fastest_growing.with_columns(pl.lit("fastest_growing").alias("ranking_type")))
        if not frames:
            return pl.DataFrame()
        return pl.concat(frames, how="diagonal_relaxed")

    @staticmethod
    def _merge_trends(
        system_trends: pl.DataFrame,
        category_trends: pl.DataFrame,
        bank_trends: pl.DataFrame,
    ) -> pl.DataFrame:
        frames: list[pl.DataFrame] = []
        if system_trends.height > 0:
            frames.append(system_trends.with_columns(pl.lit("system").alias("scope")))
        if category_trends.height > 0:
            frames.append(category_trends.with_columns(pl.lit("category").alias("scope")))
        if bank_trends.height > 0:
            frames.append(bank_trends.with_columns(pl.lit("bank").alias("scope")))
        if not frames:
            return pl.DataFrame()
        return pl.concat(frames, how="diagonal_relaxed")

    # ------------------------------------------------------------------
    # Write helper
    # ------------------------------------------------------------------

    def _write(
        self, result: AnalyticsExportResult, filename: str, df: pl.DataFrame
    ) -> None:
        path = self._output_dir / filename
        if df.height == 0:
            logger.warning("Skipping %s — empty DataFrame", filename)
            return
        df.write_parquet(str(path))
        size = path.stat().st_size
        result.files_written.append(filename)
        result.file_sizes[filename] = size
        result.row_counts[filename] = df.height
        logger.info(
            "Written: %s  (%d rows, %.1f KB)", filename, df.height, size / 1024
        )
