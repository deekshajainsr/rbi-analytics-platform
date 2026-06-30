"""
market_share.py
===============
Check 2: Validate that market share columns sum to ≈ 100% for every month.

Proof of correctness
--------------------
For each (year, month):
    share_i = bank_value_i.fill_null(0) / system_total × 100
    Σ share_i = Σ bank_value_i.fill_null(0) / system_total × 100
              = system_total / system_total × 100
              = 100

Therefore shares MUST sum to exactly 100 (within float64 precision).
Any deviation > 1e-6 percentage points indicates a computation error.
"""

from __future__ import annotations

import logging
from pathlib import Path

import polars as pl

from analytics.validation.base import (
    CRITICAL, WARNING, INFO,
    ValidationCheck, ValidatorResult,
)

logger = logging.getLogger(__name__)

_SHARE_COLS: tuple[str, ...] = (
    "atm_share_pct",
    "pos_share_pct",
    "credit_card_share_pct",
    "debit_card_share_pct",
    "total_card_share_pct",
    "txn_vol_share_pct",
    "txn_val_share_pct",
    "atm_txn_vol_share_pct",
    "pos_txn_vol_share_pct",
)

_TOL_PCT = 1e-4   # max allowed deviation from 100.0 (percentage points)


class MarketShareValidator:
    """
    Validates market_share.parquet: per-month share sums must equal 100%.

    Parameters
    ----------
    analytics_dir:
        Directory containing ``market_share.parquet``.
    """

    def __init__(self, analytics_dir: Path) -> None:
        self._analytics_dir = analytics_dir

    def validate(self) -> ValidatorResult:
        result = ValidatorResult("market_share")
        ms_path = self._analytics_dir / "market_share.parquet"

        if not ms_path.exists():
            result.add(ValidationCheck(
                name="market_share_file_exists",
                passed=False,
                severity=CRITICAL,
                message=f"market_share.parquet not found at {ms_path}",
            ))
            return result

        logger.info("MarketShareValidator: loading market_share.parquet...")
        ms = pl.read_parquet(str(ms_path))

        for check in self._check_share_sums(ms):
            result.add(check)

        result.add(self._check_share_bounds(ms))
        return result

    # ------------------------------------------------------------------
    # Checks
    # ------------------------------------------------------------------

    @staticmethod
    def _check_share_sums(ms: pl.DataFrame) -> list[ValidationCheck]:
        """For each share column: monthly sums must all equal 100."""
        checks: list[ValidationCheck] = []
        available = [c for c in _SHARE_COLS if c in ms.columns]

        if not available:
            checks.append(ValidationCheck(
                name="market_share_columns_present",
                passed=False,
                severity=CRITICAL,
                message="No expected share columns found in market_share.parquet",
            ))
            return checks

        sums = (
            ms
            .group_by(["year", "month"])
            .agg([pl.col(c).sum().alias(c) for c in available])
            .sort(["year", "month"])
        )

        for col in available:
            deviations = sums.with_columns(
                (pl.col(col) - 100.0).abs().alias("_dev")
            )
            bad = deviations.filter(pl.col("_dev") > _TOL_PCT)
            max_dev = float(deviations["_dev"].max() or 0)
            passed  = bad.height == 0

            details: dict = {
                "months_checked": sums.height,
                "max_deviation_from_100":  max_dev,
                "tolerance": _TOL_PCT,
            }
            if not passed:
                details["failing_months"] = bad.height
                details["sample"] = (
                    bad.select(["year", "month", col, "_dev"])
                    .rename({"_dev": "deviation"})
                    .head(10)
                    .to_dicts()
                )

            checks.append(ValidationCheck(
                name=f"share_sum_{col}",
                passed=passed,
                severity=CRITICAL,
                message=(
                    f"'{col}': monthly sums all equal 100% (max dev={max_dev:.2e})"
                    if passed
                    else f"'{col}': {bad.height} months deviate from 100% (max dev={max_dev:.4f})"
                ),
                details=details,
            ))

        return checks

    @staticmethod
    def _check_share_bounds(ms: pl.DataFrame) -> ValidationCheck:
        """All individual bank shares must be in [0, 100]."""
        available = [c for c in _SHARE_COLS if c in ms.columns]
        out_of_bounds_total = 0

        for col in available:
            oob = ms.filter(
                pl.col(col).is_not_null()
                & ((pl.col(col) < 0) | (pl.col(col) > 100.0 + _TOL_PCT))
            )
            out_of_bounds_total += oob.height

        passed = out_of_bounds_total == 0
        return ValidationCheck(
            name="share_values_in_range",
            passed=passed,
            severity=CRITICAL,
            message=(
                "All individual share values are within [0, 100]"
                if passed
                else f"{out_of_bounds_total} share value(s) outside [0, 100]"
            ),
            details={"out_of_bounds_count": out_of_bounds_total},
        )
