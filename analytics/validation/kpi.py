"""
kpi.py
======
Check 1: Validate KPI totals against the master dataset.

Strategy
--------
1. Load master via DataFilter.load_and_prepare().
2. Recompute system-level monthly aggregations (group_by year, month).
3. Load kpi_summary.parquet (granularity == 'system').
4. Join on (year, month) and compare each metric.

Tolerance
---------
Integer metrics (counts): exact (max absolute diff = 0).
Float metrics (lakh values): relative ≤ 1e-6.
total_banks (n_unique): exact.
"""

from __future__ import annotations

import logging
from pathlib import Path

import polars as pl

from analytics.metrics.filters import DataFilter
from analytics.validation.base import (
    CRITICAL, WARNING, INFO,
    ValidationCheck, ValidatorResult,
)

logger = logging.getLogger(__name__)

_REL_TOL = 1e-6   # relative tolerance for float metrics

# (master_col, kpi_col, is_float)
_METRIC_MAP: tuple[tuple[str, str, bool], ...] = (
    ("total_atm",          "total_atm",          False),
    ("total_pos",          "total_pos",          False),
    ("credit_cards",       "total_credit_cards", False),
    ("debit_cards",        "total_debit_cards",  False),
    ("total_cards",        "total_cards",        False),
    ("cc_total_vol",       "cc_total_vol",       False),
    ("dc_total_vol",       "dc_total_vol",       False),
    ("total_txn_vol",      "total_txn_vol",      False),
    ("cc_total_val_lakh",  "cc_total_val_lakh",  True),
    ("dc_total_val_lakh",  "dc_total_val_lakh",  True),
    ("total_txn_val_lakh", "total_txn_val_lakh", True),
    ("atm_txn_vol",        "atm_txn_vol",        False),
    ("pos_txn_vol",        "pos_txn_vol",        False),
    ("pos_txn_val_lakh",   "pos_txn_val_lakh",   True),
)


class KPIValidator:
    """
    Validates kpi_summary.parquet against recomputed master totals.

    Parameters
    ----------
    master_path:
        Path to ``master_bank_statistics.parquet``.
    analytics_dir:
        Directory containing ``kpi_summary.parquet``.
    """

    def __init__(self, master_path: Path, analytics_dir: Path) -> None:
        self._master_path  = master_path
        self._analytics_dir = analytics_dir

    def validate(self) -> ValidatorResult:
        result = ValidatorResult("kpi")
        kpi_path = self._analytics_dir / "kpi_summary.parquet"

        if not kpi_path.exists():
            result.add(ValidationCheck(
                name="kpi_file_exists",
                passed=False,
                severity=CRITICAL,
                message=f"kpi_summary.parquet not found at {kpi_path}",
            ))
            return result

        logger.info("KPIValidator: loading data...")
        df = DataFilter.load_and_prepare(self._master_path)
        kpi_stored = pl.read_parquet(str(kpi_path))
        kpi_system = kpi_stored.filter(pl.col("granularity") == "system")

        result.add(self._check_month_coverage(df, kpi_system))
        result.add(self._check_total_banks(df, kpi_system))
        for check in self._check_metric_totals(df, kpi_system):
            result.add(check)

        return result

    # ------------------------------------------------------------------
    # Individual checks
    # ------------------------------------------------------------------

    @staticmethod
    def _check_month_coverage(
        df: pl.DataFrame, kpi: pl.DataFrame
    ) -> ValidationCheck:
        master_months = df.select(["year", "month"]).unique().height
        kpi_months    = kpi.select(["year", "month"]).unique().height
        passed = master_months == kpi_months
        return ValidationCheck(
            name="kpi_month_coverage",
            passed=passed,
            severity=CRITICAL,
            message=(
                f"Month coverage matches: {kpi_months} months"
                if passed
                else f"Month count mismatch: master={master_months}, kpi={kpi_months}"
            ),
            details={"master_months": master_months, "kpi_months": kpi_months},
        )

    @staticmethod
    def _check_total_banks(
        df: pl.DataFrame, kpi: pl.DataFrame
    ) -> ValidationCheck:
        recomputed = (
            df
            .group_by(["year", "month"])
            .agg(pl.col("standardized_bank_name").n_unique().alias("total_banks_r"))
            .sort(["year", "month"])
        )
        comparison = (
            kpi
            .select(["year", "month", "total_banks"])
            .join(recomputed, on=["year", "month"], how="inner")
            .with_columns((pl.col("total_banks") - pl.col("total_banks_r")).abs().alias("diff"))
        )
        bad = comparison.filter(pl.col("diff") > 0)
        passed = bad.height == 0
        details: dict = {"months_checked": comparison.height}
        if not passed:
            details["mismatch_count"] = bad.height
            details["sample"] = bad.head(5).to_dicts()
        return ValidationCheck(
            name="kpi_total_banks",
            passed=passed,
            severity=CRITICAL,
            message=(
                f"total_banks correct for all {comparison.height} months"
                if passed
                else f"total_banks mismatch in {bad.height} months"
            ),
            details=details,
        )

    @staticmethod
    def _check_metric_totals(
        df: pl.DataFrame, kpi: pl.DataFrame
    ) -> list[ValidationCheck]:
        # Recompute all sums at once
        available_master_cols = [
            (mc, kc, is_float)
            for mc, kc, is_float in _METRIC_MAP
            if mc in df.columns and kc in kpi.columns
        ]

        sum_exprs = [pl.col(mc).sum().alias(f"{mc}_r") for mc, _, _ in available_master_cols]
        recomputed = (
            df
            .group_by(["year", "month"])
            .agg(sum_exprs)
        )

        joined = kpi.join(recomputed, on=["year", "month"], how="inner")

        checks: list[ValidationCheck] = []
        for master_col, kpi_col, is_float in available_master_cols:
            r_col = f"{master_col}_r"
            if kpi_col not in joined.columns or r_col not in joined.columns:
                continue

            cmp = joined.with_columns([
                pl.col(kpi_col).alias("stored"),
                pl.col(r_col).alias("recomputed"),
            ])

            if is_float:
                cmp = cmp.with_columns(
                    pl.when(pl.col("recomputed").abs() > 0)
                    .then(
                        (pl.col("stored") - pl.col("recomputed")).abs()
                        / pl.col("recomputed").abs()
                    )
                    .otherwise(
                        (pl.col("stored") - pl.col("recomputed")).abs()
                    )
                    .alias("rel_diff")
                )
                bad = cmp.filter(pl.col("rel_diff") > _REL_TOL)
                max_diff = float(cmp["rel_diff"].max() or 0)
                diff_label = f"max relative diff = {max_diff:.2e}"
            else:
                cmp = cmp.with_columns(
                    (pl.col("stored") - pl.col("recomputed")).abs().alias("abs_diff")
                )
                bad = cmp.filter(pl.col("abs_diff") > 0)
                max_diff = float(cmp["abs_diff"].max() or 0)
                diff_label = f"max absolute diff = {max_diff:.0f}"

            passed = bad.height == 0
            details: dict = {
                "months_checked": cmp.height,
                diff_label.split(" = ")[0].replace(" ", "_"): max_diff,
            }
            if not passed:
                details["mismatch_count"] = bad.height
                details["sample"] = (
                    bad.select(["year", "month", "stored", "recomputed"])
                    .head(5)
                    .to_dicts()
                )

            checks.append(ValidationCheck(
                name=f"kpi_{kpi_col}",
                passed=passed,
                severity=CRITICAL,
                message=(
                    f"'{kpi_col}': matches master for all {cmp.height} months"
                    if passed
                    else f"'{kpi_col}': mismatch in {bad.height} months ({diff_label})"
                ),
                details=details,
            ))

        return checks
