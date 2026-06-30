"""
integrity.py
============
Checks 7 & 8: structural integrity of the master dataset.

Checks
------
duplicate_bank_months   CRITICAL — no (bank, year, month) appears more than once
impossible_<metric>     CRITICAL — derived metric columns must be non-negative
"""

from __future__ import annotations

import logging
from pathlib import Path

import polars as pl

from analytics.metrics.filters import DataFilter
from analytics.validation.base import (
    CRITICAL, WARNING,
    ValidationCheck, ValidatorResult,
)

logger = logging.getLogger(__name__)

# Derived columns that must always be >= 0
_NON_NEGATIVE_COLS: tuple[str, ...] = (
    "total_atm",
    "total_pos",
    "credit_cards",
    "debit_cards",
    "total_cards",
    "cc_total_vol",
    "dc_total_vol",
    "total_txn_vol",
    "cc_total_val_lakh",
    "dc_total_val_lakh",
    "total_txn_val_lakh",
    "atm_txn_vol",
    "pos_txn_vol",
    "pos_txn_val_lakh",
)


class IntegrityValidator:
    """
    Validates structural integrity of the master dataset.

    Parameters
    ----------
    master_path:
        Path to ``master_bank_statistics.parquet``.
    """

    def __init__(self, master_path: Path) -> None:
        self._master_path = master_path

    def validate(self) -> ValidatorResult:
        result = ValidatorResult("integrity")
        logger.info("IntegrityValidator: loading master dataset...")
        df = DataFilter.load_and_prepare(self._master_path)
        logger.info("IntegrityValidator: %d bank rows loaded", df.height)

        result.add(self._check_duplicates(df))
        for check in self._check_non_negative(df):
            result.add(check)

        return result

    # ------------------------------------------------------------------
    # Check 7: Duplicate bank-month rows
    # ------------------------------------------------------------------

    @staticmethod
    def _check_duplicates(df: pl.DataFrame) -> ValidationCheck:
        dup_counts = (
            df
            .group_by(["standardized_bank_name", "year", "month"])
            .agg(pl.len().alias("cnt"))
            .filter(pl.col("cnt") > 1)
        )
        n_dup_groups = dup_counts.height
        n_dup_rows   = int(dup_counts["cnt"].sum()) if n_dup_groups > 0 else 0

        passed = n_dup_groups == 0
        details: dict = {
            "duplicate_groups": n_dup_groups,
            "duplicate_rows":   n_dup_rows,
        }
        if not passed:
            sample = (
                dup_counts
                .sort("cnt", descending=True)
                .head(10)
                .to_dicts()
            )
            details["sample"] = sample

        return ValidationCheck(
            name="duplicate_bank_months",
            passed=passed,
            severity=CRITICAL,
            message=(
                "No duplicate (bank, year, month) rows"
                if passed
                else f"{n_dup_groups} duplicate groups ({n_dup_rows} extra rows) in master dataset"
            ),
            details=details,
        )

    # ------------------------------------------------------------------
    # Check 8: Impossible (negative) values
    # ------------------------------------------------------------------

    @staticmethod
    def _check_non_negative(df: pl.DataFrame) -> list[ValidationCheck]:
        checks: list[ValidationCheck] = []
        for col in _NON_NEGATIVE_COLS:
            if col not in df.columns:
                checks.append(ValidationCheck(
                    name=f"non_negative_{col}",
                    passed=True,
                    severity=INFO,
                    message=f"Column '{col}' not present — skipped",
                ))
                continue

            neg_rows = df.filter(pl.col(col) < 0)
            n = neg_rows.height
            passed = n == 0

            details: dict = {"negative_count": n}
            if not passed:
                sample = (
                    neg_rows
                    .select(["standardized_bank_name", "year", "month", col])
                    .sort(col)
                    .head(10)
                    .to_dicts()
                )
                details["sample"] = sample
                details["min_value"] = float(neg_rows[col].min())

            checks.append(ValidationCheck(
                name=f"non_negative_{col}",
                passed=passed,
                severity=CRITICAL,
                message=(
                    f"'{col}': all values non-negative"
                    if passed
                    else f"'{col}': {n} row(s) with negative values"
                ),
                details=details,
            ))

        return checks
