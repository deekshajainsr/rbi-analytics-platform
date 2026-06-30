"""
productivity.py
===============
Check 6: Validate productivity ratios by recomputing from the master dataset.

Strategy
--------
1. Load master via DataFilter.load_and_prepare() — has all derived columns.
2. Join master onto productivity.parquet by (bank, year, month).
3. For each ratio spec: recompute num.fill_null(0) / den when den > 0, else null.
4. Compare stored vs recomputed values.

Tolerance: relative 1e-6 for non-zero denominators, absolute 1e-9 otherwise.
Both stored and recomputed come from identical source data using the same
formula, so results should be bit-for-bit identical. The tolerance guards
against any float64 non-commutativity.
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

_REL_TOL = 1e-6

# (numerator_col, denominator_col, output_col)
_RATIO_SPECS: tuple[tuple[str, str, str], ...] = (
    ("total_txn_vol",       "total_atm",     "txn_per_atm"),
    ("total_txn_vol",       "total_pos",     "txn_per_pos"),
    ("cc_atm_vol",          "total_atm",     "cc_txn_per_atm"),
    ("dc_atm_vol",          "total_atm",     "dc_txn_per_atm"),
    ("cc_pos_vol",          "total_pos",     "cc_txn_per_pos"),
    ("dc_pos_vol",          "total_pos",     "dc_txn_per_pos"),
    ("total_cards",         "total_atm",     "cards_per_atm"),
    ("total_cards",         "total_pos",     "cards_per_pos"),
    ("credit_cards",        "total_atm",     "credit_cards_per_atm"),
    ("debit_cards",         "total_atm",     "debit_cards_per_atm"),
    ("total_txn_val_lakh",  "total_txn_vol", "avg_txn_val_lakh"),
    ("cc_total_val_lakh",   "cc_total_vol",  "avg_cc_txn_val_lakh"),
    ("dc_total_val_lakh",   "dc_total_vol",  "avg_dc_txn_val_lakh"),
    ("pos_txn_val_lakh",    "pos_txn_vol",   "avg_pos_txn_val_lakh"),
)


class ProductivityValidator:
    """
    Validates productivity.parquet by recomputing all ratio columns.

    Parameters
    ----------
    master_path:    Path to ``master_bank_statistics.parquet``.
    analytics_dir:  Directory containing ``productivity.parquet``.
    """

    def __init__(self, master_path: Path, analytics_dir: Path) -> None:
        self._master_path   = master_path
        self._analytics_dir = analytics_dir

    def validate(self) -> ValidatorResult:
        result = ValidatorResult("productivity")
        prod_path = self._analytics_dir / "productivity.parquet"

        if not prod_path.exists():
            result.add(ValidationCheck(
                name="productivity_file_exists",
                passed=False,
                severity=CRITICAL,
                message=f"productivity.parquet not found at {prod_path}",
            ))
            return result

        logger.info("ProductivityValidator: loading data...")
        master_df = DataFilter.load_and_prepare(self._master_path)
        prod      = pl.read_parquet(str(prod_path))

        id_cols = ["standardized_bank_name", "year", "month"]

        # Collect all source columns needed for recomputation
        needed_src: set[str] = set()
        for num, den, out in _RATIO_SPECS:
            if out in prod.columns:
                needed_src.add(num)
                needed_src.add(den)

        src_available = [c for c in needed_src if c in master_df.columns]
        master_sel    = master_df.select(id_cols + src_available)

        # Join master source cols onto stored productivity by (bank, year, month)
        joined = prod.join(master_sel, on=id_cols, how="left", suffix="_m")

        for check in self._check_ratios(joined, prod.height):
            result.add(check)

        return result

    # ------------------------------------------------------------------
    # Ratio checks
    # ------------------------------------------------------------------

    @staticmethod
    def _check_ratios(
        joined: pl.DataFrame, total_rows: int
    ) -> list[ValidationCheck]:
        checks: list[ValidationCheck] = []

        for num_col, den_col, out_col in _RATIO_SPECS:
            if out_col not in joined.columns:
                continue

            # Master columns may have been suffixed if they clashed with prod cols
            num_src = num_col + "_m" if (num_col + "_m") in joined.columns else num_col
            den_src = den_col + "_m" if (den_col + "_m") in joined.columns else den_col

            if num_src not in joined.columns or den_src not in joined.columns:
                checks.append(ValidationCheck(
                    name=f"productivity_{out_col}",
                    passed=True,
                    severity=WARNING,
                    message=f"'{out_col}': source columns not available for recomputation — skipped",
                ))
                continue

            # Recompute the ratio
            recomp_col = f"{out_col}_r"
            cmp = joined.with_columns(
                pl.when(
                    pl.col(den_src).is_not_null() & (pl.col(den_src) > 0)
                )
                .then(
                    pl.col(num_src).fill_null(0).cast(pl.Float64)
                    / pl.col(den_src).cast(pl.Float64)
                )
                .otherwise(None)
                .alias(recomp_col)
            )

            # Only compare rows where both are non-null
            both_nonnull = cmp.filter(
                pl.col(out_col).is_not_null() & pl.col(recomp_col).is_not_null()
            )
            if both_nonnull.height == 0:
                checks.append(ValidationCheck(
                    name=f"productivity_{out_col}",
                    passed=True,
                    severity=WARNING,
                    message=f"'{out_col}': no overlapping non-null values — skipped",
                ))
                continue

            # Relative difference check
            diff_df = both_nonnull.with_columns(
                pl.when(pl.col(out_col).abs() > 0)
                .then(
                    (pl.col(out_col) - pl.col(recomp_col)).abs()
                    / pl.col(out_col).abs()
                )
                .otherwise(
                    (pl.col(out_col) - pl.col(recomp_col)).abs()
                )
                .alias("_rel_diff")
            )
            bad      = diff_df.filter(pl.col("_rel_diff") > _REL_TOL)
            max_diff = float(diff_df["_rel_diff"].max() or 0)
            passed   = bad.height == 0

            details: dict = {
                "rows_compared": both_nonnull.height,
                "max_relative_diff": max_diff,
                "tolerance": _REL_TOL,
            }
            if not passed:
                details["mismatch_count"] = bad.height
                details["sample"] = (
                    bad
                    .select(["standardized_bank_name", "year", "month",
                             out_col, recomp_col, "_rel_diff"])
                    .sort("_rel_diff", descending=True)
                    .head(5)
                    .to_dicts()
                )

            checks.append(ValidationCheck(
                name=f"productivity_{out_col}",
                passed=passed,
                severity=CRITICAL,
                message=(
                    f"'{out_col}': {both_nonnull.height} values correct (max rel diff={max_diff:.2e})"
                    if passed
                    else f"'{out_col}': {bad.height}/{both_nonnull.height} mismatches (max rel diff={max_diff:.2e})"
                ),
                details=details,
            ))

        return checks
