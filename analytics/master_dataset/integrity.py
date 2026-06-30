"""
integrity.py
============
Step 4 of the master dataset build: validate data integrity and surface
data-quality issues.

Checks performed (on bank rows only unless stated)
----------------------------------------------------
1. Duplicate (standardized_bank_name, year, month) tuples.
   Within the master dataset a given bank should appear at most once per
   reporting month.  Duplicates indicate a double-load or a crosswalk
   collision.

2. Missing months per bank.
   For each bank, compute the months where a row is absent across the full
   date range observed in the dataset.  A bank that legitimately starts or
   stops reporting mid-period will show as "missing" for the absent months
   — this is expected and reported for transparency.

No rows are removed.  All issues are collected in ``IntegrityResult``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import polars as pl

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class IntegrityResult:
    """Outcome of the integrity checks."""

    # Duplicate check
    duplicate_check_passed: bool = True
    duplicate_count: int = 0
    duplicate_details: list[dict] = field(default_factory=list)

    # Coverage check
    coverage_check_run: bool = False
    total_bank_months_expected: int = 0   # unique banks × total months in dataset
    total_bank_months_actual: int = 0     # actual bank-row count
    banks_with_gaps: int = 0             # banks missing ≥1 month
    coverage_gaps: dict[str, list[str]] = field(default_factory=dict)
    # {standardized_bank_name: ["2022-03", "2022-04", ...]}


# ---------------------------------------------------------------------------
# IntegrityChecker
# ---------------------------------------------------------------------------

class IntegrityChecker:
    """
    Validates master dataset integrity and returns an ``IntegrityResult``.

    Parameters
    ----------
    check_coverage:
        Whether to run the (potentially verbose) missing-month coverage check.
        Default True.
    """

    def __init__(self, check_coverage: bool = True) -> None:
        self._check_coverage = check_coverage

    def check(
        self, df: pl.DataFrame, label: str = ""
    ) -> IntegrityResult:
        """
        Run all integrity checks on *df* and return the result.

        Only ``row_type == 'bank'`` rows are examined.
        """
        result = IntegrityResult()

        if "row_type" not in df.columns:
            logger.warning("%s: no row_type column — skipping integrity checks", label)
            return result

        bank_df = df.filter(pl.col("row_type") == "bank")

        self._check_duplicates(bank_df, result)
        if self._check_coverage:
            self._check_missing_months(bank_df, result)

        if result.duplicate_check_passed and (
            not self._check_coverage or result.banks_with_gaps == 0
        ):
            logger.debug("%s: integrity checks passed", label)
        else:
            logger.warning(
                "%s: integrity issues — duplicates=%d  banks_with_gaps=%d",
                label, result.duplicate_count, result.banks_with_gaps,
            )
        return result

    # ------------------------------------------------------------------
    # Individual checks
    # ------------------------------------------------------------------

    @staticmethod
    def _check_duplicates(
        bank_df: pl.DataFrame, result: IntegrityResult
    ) -> None:
        if "standardized_bank_name" not in bank_df.columns:
            return

        key_cols = ["standardized_bank_name", "year", "month"]
        available = [c for c in key_cols if c in bank_df.columns]
        if len(available) < 3:
            return

        counts = (
            bank_df
            .group_by(available)
            .agg(pl.len().alias("_cnt"))
            .filter(pl.col("_cnt") > 1)
        )

        if len(counts) == 0:
            result.duplicate_check_passed = True
            result.duplicate_count = 0
        else:
            result.duplicate_check_passed = False
            result.duplicate_count = int(counts["_cnt"].sum()) - len(counts)
            result.duplicate_details = counts.to_dicts()
            logger.error(
                "Duplicate (bank, year, month) combinations found: %d rows",
                result.duplicate_count,
            )

    @staticmethod
    def _check_missing_months(
        bank_df: pl.DataFrame, result: IntegrityResult
    ) -> None:
        result.coverage_check_run = True

        if "standardized_bank_name" not in bank_df.columns:
            return

        needed = {"standardized_bank_name", "year", "month"}
        if not needed.issubset(set(bank_df.columns)):
            return

        # All (year, month) combinations present in the dataset
        all_ym = (
            bank_df
            .select(["year", "month"])
            .unique()
            .sort(["year", "month"])
        )
        all_ym_tuples: list[tuple[int, int]] = [
            (r["year"], r["month"]) for r in all_ym.iter_rows(named=True)
        ]
        total_months = len(all_ym_tuples)

        # Actual (bank, year, month) present
        actual = (
            bank_df
            .select(["standardized_bank_name", "year", "month"])
            .filter(pl.col("standardized_bank_name").is_not_null())
            .unique()
        )

        all_banks: list[str] = (
            actual["standardized_bank_name"].drop_nulls().unique().sort().to_list()
        )
        result.total_bank_months_expected = len(all_banks) * total_months
        result.total_bank_months_actual   = len(actual)

        # Build set of present (bank, year, month) for fast lookup
        present: set[tuple[str, int, int]] = set(
            (r["standardized_bank_name"], r["year"], r["month"])
            for r in actual.iter_rows(named=True)
        )

        gaps: dict[str, list[str]] = {}
        for bank in all_banks:
            missing = [
                f"{y:04d}-{m:02d}"
                for y, m in all_ym_tuples
                if (bank, y, m) not in present
            ]
            if missing:
                gaps[bank] = missing

        result.banks_with_gaps  = len(gaps)
        result.coverage_gaps    = gaps

        logger.debug(
            "Coverage: %d banks × %d months = %d expected  |  %d actual  |  %d banks with gaps",
            len(all_banks), total_months,
            result.total_bank_months_expected,
            result.total_bank_months_actual,
            result.banks_with_gaps,
        )
