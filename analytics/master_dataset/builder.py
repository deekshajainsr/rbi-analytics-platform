"""
builder.py
==========
Core orchestrator for the master dataset build.

Pipeline
--------
1. Scan ``data/cleaned/`` for ``*.parquet`` files.
2. Read each file; tag with ``source_file`` column.
3. Concatenate all frames into one master DataFrame.
4. Add derived metadata columns:
     - report_year      (Int16)  — same value as ``year``
     - report_month     (Int16)  — same value as ``month``
     - report_date      (Date)   — first day of the reporting month
     - schema_version   (String) — cleaning schema version tag
5. Apply bank merger crosswalk  → ``original_bank_name``, ``standardized_bank_name``.
6. Assign bank categories       → ``bank_category``.
7. Run integrity checks.
8. Return (master_df, BuildResult).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl

from analytics.master_dataset.bank_categories import (
    BankCategorizer, CategoryResult,
)
from analytics.master_dataset.integrity import IntegrityChecker, IntegrityResult
from analytics.master_dataset.merger import BankMerger, MergerResult

logger = logging.getLogger(__name__)

_SCHEMA_VERSION = "1.0.0"


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class BuildResult:
    """Aggregated result of the master dataset build."""

    source_files: list[str] = field(default_factory=list)
    total_rows: int = 0
    bank_rows: int = 0
    schema_version: str = _SCHEMA_VERSION
    date_range: tuple[str, str] = ("", "")        # "YYYY-MM" earliest and latest
    unique_bank_count: int = 0
    merger: MergerResult = field(default_factory=MergerResult)
    categories: CategoryResult = field(default_factory=CategoryResult)
    integrity: IntegrityResult = field(default_factory=IntegrityResult)


# ---------------------------------------------------------------------------
# MasterDatasetBuilder
# ---------------------------------------------------------------------------

class MasterDatasetBuilder:
    """
    Reads all cleaned Parquet files, appends them, and enriches with
    crosswalk + category columns.

    Parameters
    ----------
    crosswalk_csv:
        Path to ``config/bank_crosswalk.csv``.
    categories_csv:
        Path to ``config/bank_categories.csv``.
    check_coverage:
        Whether to run the missing-month coverage check (can be slow for
        large datasets with many unique banks).
    """

    def __init__(
        self,
        crosswalk_csv: Path,
        categories_csv: Path,
        check_coverage: bool = True,
    ) -> None:
        self._merger     = BankMerger(crosswalk_csv)
        self._categorizer = BankCategorizer(categories_csv)
        self._checker    = IntegrityChecker(check_coverage=check_coverage)

    def build(self, cleaned_dir: Path) -> tuple[pl.DataFrame, BuildResult]:
        """
        Build the master DataFrame from all Parquet files in *cleaned_dir*.

        Returns ``(master_df, build_result)``.
        """
        result = BuildResult()

        # ── Step 1: Discover and read source files ─────────────────────
        parquet_files = sorted(cleaned_dir.glob("*.parquet"))
        if not parquet_files:
            raise FileNotFoundError(f"No .parquet files found in {cleaned_dir}")

        logger.info("Found %d Parquet source files", len(parquet_files))
        frames: list[pl.DataFrame] = []

        for path in parquet_files:
            df = pl.read_parquet(str(path))
            df = df.with_columns(
                pl.lit(path.name).alias("source_file")
            )
            frames.append(df)
            result.source_files.append(path.name)
            logger.debug("Read %s  (%d rows)", path.name, len(df))

        # ── Step 2: Concatenate ────────────────────────────────────────
        logger.info("Concatenating %d frames...", len(frames))
        master = pl.concat(frames, how="diagonal_relaxed")
        result.total_rows = len(master)
        logger.info("Master DataFrame: %d rows × %d columns", len(master), len(master.columns))

        # ── Step 3: Add derived metadata columns ──────────────────────
        master = self._add_metadata(master)

        # ── Step 4: Apply bank merger crosswalk ───────────────────────
        logger.info("Applying bank merger crosswalk...")
        master, merger_result = self._merger.apply(master, label="master")
        result.merger = merger_result
        logger.info(
            "  Crosswalk: %d entries  |  %d unique banks mapped  |  %d rows updated",
            merger_result.crosswalk_entries,
            merger_result.unique_banks_mapped,
            merger_result.rows_mapped,
        )

        # ── Step 5: Assign bank categories ────────────────────────────
        logger.info("Assigning bank categories...")
        master, cat_result = self._categorizer.apply(master, label="master")
        result.categories = cat_result
        logger.info(
            "  Categories: %d banks categorized  |  %d unknown",
            cat_result.banks_categorized, cat_result.banks_unknown,
        )
        if cat_result.unknown_bank_names:
            for name in cat_result.unknown_bank_names:
                logger.warning("  Unknown category: %r", name)

        # ── Step 6: Populate build stats ──────────────────────────────
        if "row_type" in master.columns:
            result.bank_rows = int((master["row_type"] == "bank").sum())

        if "standardized_bank_name" in master.columns:
            result.unique_bank_count = int(
                master
                .filter(pl.col("row_type") == "bank")
                ["standardized_bank_name"]
                .drop_nulls()
                .n_unique()
            )

        if "year" in master.columns and "month" in master.columns:
            bank_df = master.filter(pl.col("row_type") == "bank")
            min_row = bank_df.sort(["year", "month"]).row(0, named=True)
            max_row = bank_df.sort(["year", "month"], descending=True).row(0, named=True)
            result.date_range = (
                f"{min_row['year']:04d}-{min_row['month']:02d}",
                f"{max_row['year']:04d}-{max_row['month']:02d}",
            )

        # ── Step 7: Integrity checks ───────────────────────────────────
        logger.info("Running integrity checks...")
        result.integrity = self._checker.check(master, label="master")

        if not result.integrity.duplicate_check_passed:
            logger.error(
                "INTEGRITY FAILURE: %d duplicate (bank, year, month) row(s)",
                result.integrity.duplicate_count,
            )

        return master, result

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _add_metadata(df: pl.DataFrame) -> pl.DataFrame:
        """Add report_year, report_month, report_date, schema_version."""
        # report_year / report_month — same values as year / month
        df = df.with_columns([
            pl.col("year").alias("report_year"),
            pl.col("month").alias("report_month"),
        ])

        # report_date — first day of the reporting month as a Date
        month_padded = (
            pl.when(pl.col("month") < 10)
            .then(pl.lit("0") + pl.col("month").cast(pl.Utf8))
            .otherwise(pl.col("month").cast(pl.Utf8))
        )
        date_str = (
            pl.col("year").cast(pl.Utf8) + pl.lit("-") + month_padded + pl.lit("-01")
        )
        df = df.with_columns(
            date_str.str.to_date("%Y-%m-%d").alias("report_date")
        )

        # schema_version — constant tag
        df = df.with_columns(
            pl.lit(_SCHEMA_VERSION).alias("schema_version")
        )

        return df
