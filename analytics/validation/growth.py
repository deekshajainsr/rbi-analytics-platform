"""
growth.py
=========
Checks 3 & 4: Validate MoM and YoY growth calculations against the master.

Strategy
--------
For each bank-month in growth_metrics.parquet (growth_type == 'periodic'):
1. Recompute MoM% and YoY% independently using the same self-join formula
   as GrowthCalculator, but operating directly on the master dataset.
2. Compare stored vs recomputed values.

Recomputation formula (mirrors growth.py)
-----------------------------------------
MoM:  prev = lookup(bank, year*12+(month-1)-1)  ← previous calendar month
YoY:  prev = lookup(bank, year*12+(month-1)-12) ← same month prior year

pct_change = (current.fill_null(0) - prev) / |prev| × 100
             when prev is not null and prev != 0, else null

Tolerance: 1e-4 absolute percentage points (same formula, same data,
           tiny float64 non-commutativity guard).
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

_TOL_PCT = 1e-4   # absolute tolerance in percentage points

_GROWTH_METRICS: tuple[str, ...] = (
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
)


class GrowthValidator:
    """
    Validates MoM and YoY calculations in growth_metrics.parquet.

    Parameters
    ----------
    master_path:    Path to ``master_bank_statistics.parquet``.
    analytics_dir:  Directory containing ``growth_metrics.parquet``.
    """

    def __init__(self, master_path: Path, analytics_dir: Path) -> None:
        self._master_path   = master_path
        self._analytics_dir = analytics_dir

    def validate(self) -> ValidatorResult:
        result = ValidatorResult("growth")
        growth_path = self._analytics_dir / "growth_metrics.parquet"

        if not growth_path.exists():
            result.add(ValidationCheck(
                name="growth_file_exists",
                passed=False,
                severity=CRITICAL,
                message=f"growth_metrics.parquet not found at {growth_path}",
            ))
            return result

        logger.info("GrowthValidator: loading data...")
        master_df = DataFilter.load_and_prepare(self._master_path)
        stored_all = pl.read_parquet(str(growth_path))
        periodic   = stored_all.filter(pl.col("growth_type") == "periodic")

        if periodic.height == 0:
            result.add(ValidationCheck(
                name="growth_periodic_rows",
                passed=False,
                severity=CRITICAL,
                message="No periodic rows found in growth_metrics.parquet",
            ))
            return result

        logger.info("GrowthValidator: recomputing MoM...")
        for check in self._validate_periodic(master_df, periodic, shift=1, label="mom"):
            result.add(check)

        logger.info("GrowthValidator: recomputing YoY...")
        for check in self._validate_periodic(master_df, periodic, shift=12, label="yoy"):
            result.add(check)

        return result

    # ------------------------------------------------------------------
    # Core recomputation
    # ------------------------------------------------------------------

    def _validate_periodic(
        self,
        master_df: pl.DataFrame,
        periodic: pl.DataFrame,
        shift: int,
        label: str,
    ) -> list[ValidationCheck]:
        """
        Recompute period-over-period growth for *shift* months back and
        compare with stored values in *periodic*.
        """
        suffix = f"_{label}_pct"
        metric_cols = [m for m in _GROWTH_METRICS if m in master_df.columns]

        # Build prev-period lookup
        prev_lookup = master_df.select(
            ["standardized_bank_name", "year", "month"] + metric_cols
        ).rename({m: f"{m}_prev" for m in metric_cols})

        # Add prev year/month columns to master
        recomputed = master_df.with_columns([
            (
                (pl.col("year") * 12 + (pl.col("month") - 1) - shift) // 12
            ).alias("_prev_year"),
            (
                (pl.col("year") * 12 + (pl.col("month") - 1) - shift) % 12 + 1
            ).alias("_prev_month"),
        ]).join(
            prev_lookup,
            left_on=["standardized_bank_name", "_prev_year", "_prev_month"],
            right_on=["standardized_bank_name", "year", "month"],
            how="left",
        ).drop(["_prev_year", "_prev_month"])

        # Compute growth % for each metric
        pct_exprs = []
        for m in metric_cols:
            prev_col = f"{m}_prev"
            if prev_col not in recomputed.columns:
                continue
            pct_exprs.append(
                pl.when(
                    pl.col(prev_col).is_not_null() & (pl.col(prev_col) != 0)
                )
                .then(
                    (pl.col(m).fill_null(0) - pl.col(prev_col))
                    / pl.col(prev_col).abs()
                    * 100.0
                )
                .otherwise(None)
                .alias(f"{m}{suffix}_r")
            )
        if not pct_exprs:
            return []

        recomputed = recomputed.with_columns(pct_exprs)

        # Select just id + recomputed pct cols
        id_cols = ["standardized_bank_name", "year", "month"]
        recomputed_pct = recomputed.select(
            id_cols + [f"{m}{suffix}_r" for m in metric_cols if f"{m}{suffix}_r" in recomputed.columns]
        )

        # Load stored columns from periodic
        stored_pct_cols = [c for c in periodic.columns if c.endswith(suffix)]
        stored_sel = periodic.select(id_cols + stored_pct_cols)

        # Join and compare
        comparison = stored_sel.join(recomputed_pct, on=id_cols, how="left")

        checks: list[ValidationCheck] = []
        for m in metric_cols:
            stored_col   = f"{m}{suffix}"
            computed_col = f"{m}{suffix}_r"
            if stored_col not in comparison.columns or computed_col not in comparison.columns:
                continue

            both_nonnull = comparison.filter(
                pl.col(stored_col).is_not_null() & pl.col(computed_col).is_not_null()
            )
            if both_nonnull.height == 0:
                # stored column is all null — just check recomputed nulls agree
                stored_nonnull_count = comparison.filter(pl.col(stored_col).is_not_null()).height
                checks.append(ValidationCheck(
                    name=f"growth_{label}_{m}",
                    passed=stored_nonnull_count == 0,
                    severity=CRITICAL,
                    message=(
                        f"'{m}' {label.upper()}: no non-null stored values (both sides null)"
                        if stored_nonnull_count == 0
                        else f"'{m}' {label.upper()}: stored has {stored_nonnull_count} non-null rows but recomputed has none"
                    ),
                ))
                continue

            diff_df = both_nonnull.with_columns(
                (pl.col(stored_col) - pl.col(computed_col)).abs().alias("_abs_diff")
            )
            bad      = diff_df.filter(pl.col("_abs_diff") > _TOL_PCT)
            max_diff = float(diff_df["_abs_diff"].max() or 0)
            passed   = bad.height == 0

            details: dict = {
                "rows_compared": both_nonnull.height,
                "max_abs_diff":  max_diff,
                "tolerance":     _TOL_PCT,
            }
            if not passed:
                details["mismatch_count"] = bad.height
                details["sample"] = (
                    bad
                    .select(["standardized_bank_name", "year", "month",
                             stored_col, computed_col, "_abs_diff"])
                    .sort("_abs_diff", descending=True)
                    .head(5)
                    .to_dicts()
                )

            checks.append(ValidationCheck(
                name=f"growth_{label}_{m}",
                passed=passed,
                severity=CRITICAL,
                message=(
                    f"'{m}' {label.upper()}: {both_nonnull.height} values correct (max diff={max_diff:.2e})"
                    if passed
                    else f"'{m}' {label.upper()}: {bad.height}/{both_nonnull.height} values mismatch (max diff={max_diff:.6f})"
                ),
                details=details,
            ))

        return checks
