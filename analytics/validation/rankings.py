"""
rankings.py
===========
Check 5: Validate rankings by recomputing Top-10 directly from master.

Checks performed
----------------
For each metric in _RANK_METRICS:

  latest_rank1_correct
      The stored rank-1 bank in the latest snapshot must have the same value
      as the master maximum for that (metric, latest_month).

  latest_top10_set_correct
      The SET of stored top-10 banks must equal the recomputed top-10 set.
      Ties at position 10 are handled: if multiple banks share the 10th-rank
      value, any valid subset of size 10 is accepted.

  monthly_rank1_correct   (spot-check every month)
      For every month in top_bottom, the stored rank-1 value must equal the
      master maximum for that month.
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

_RANK_METRICS: tuple[str, ...] = (
    "total_atm",
    "total_pos",
    "credit_cards",
    "debit_cards",
    "total_cards",
    "total_txn_vol",
    "total_txn_val_lakh",
)

_TOP_N = 10


class RankingsValidator:
    """
    Validates rankings.parquet against recomputed master rankings.

    Parameters
    ----------
    master_path:    Path to ``master_bank_statistics.parquet``.
    analytics_dir:  Directory containing ``rankings.parquet``.
    """

    def __init__(self, master_path: Path, analytics_dir: Path) -> None:
        self._master_path   = master_path
        self._analytics_dir = analytics_dir

    def validate(self) -> ValidatorResult:
        result = ValidatorResult("rankings")
        rank_path = self._analytics_dir / "rankings.parquet"

        if not rank_path.exists():
            result.add(ValidationCheck(
                name="rankings_file_exists",
                passed=False,
                severity=CRITICAL,
                message=f"rankings.parquet not found at {rank_path}",
            ))
            return result

        logger.info("RankingsValidator: loading data...")
        master_df = DataFilter.load_and_prepare(self._master_path)
        rankings  = pl.read_parquet(str(rank_path))

        # --- latest snapshot checks ---
        latest_snap = rankings.filter(pl.col("ranking_type") == "latest")
        if latest_snap.height > 0:
            latest_year  = master_df["year"].max()
            latest_month = master_df.filter(pl.col("year") == latest_year)["month"].max()
            snap_df      = master_df.filter(
                (pl.col("year") == latest_year) & (pl.col("month") == latest_month)
            )

            for check in self._validate_latest_top10(latest_snap, snap_df, "top"):
                result.add(check)
            for check in self._validate_latest_top10(latest_snap, snap_df, "bottom"):
                result.add(check)

        # --- monthly rank-1 spot-check ---
        top_bottom = rankings.filter(pl.col("ranking_type") == "monthly")
        if top_bottom.height > 0:
            for check in self._validate_monthly_rank1(top_bottom, master_df):
                result.add(check)

        return result

    # ------------------------------------------------------------------
    # Latest snapshot: top-10 set and rank-1 value
    # ------------------------------------------------------------------

    def _validate_latest_top10(
        self,
        latest_snap: pl.DataFrame,
        snap_df: pl.DataFrame,
        rank_type: str,
    ) -> list[ValidationCheck]:
        descending = rank_type == "top"
        checks: list[ValidationCheck] = []

        available = [
            m for m in _RANK_METRICS
            if m in snap_df.columns
            and latest_snap.filter(
                (pl.col("metric") == m) & (pl.col("rank_type") == rank_type)
            ).height > 0
        ]

        for metric in available:
            stored_rows = latest_snap.filter(
                (pl.col("metric") == metric) & (pl.col("rank_type") == rank_type)
            )

            if metric not in snap_df.columns:
                continue

            # Recompute top-N from master
            recomp = (
                snap_df
                .filter(pl.col(metric).is_not_null())
                .sort(metric, descending=descending)
                .head(_TOP_N)
            )
            if recomp.height == 0:
                continue

            stored_banks  = set(stored_rows["standardized_bank_name"].to_list())
            recomp_banks  = set(recomp["standardized_bank_name"].to_list())
            stored_rank1_val  = stored_rows.filter(pl.col("rank") == 1)["value"].to_list()
            recomp_rank1_val  = recomp.head(1)[metric].to_list()

            # Rank-1 value check
            rank1_ok = (
                len(stored_rank1_val) == 1
                and len(recomp_rank1_val) == 1
                and abs(stored_rank1_val[0] - recomp_rank1_val[0]) < 1.0
            )

            # Set check: handle ties at boundary
            # All stored banks that are NOT in recomp_banks must have value == 10th value
            threshold_val = recomp.tail(1)[metric].item()
            extra_banks   = stored_banks - recomp_banks
            valid_extras  = all(
                snap_df.filter(pl.col("standardized_bank_name") == b)[metric].item()
                == threshold_val
                for b in extra_banks
                if snap_df.filter(pl.col("standardized_bank_name") == b).height > 0
            )
            set_ok = (len(extra_banks) == 0) or valid_extras

            passed  = rank1_ok and set_ok
            details: dict = {
                "rank_type":        rank_type,
                "metric":           metric,
                "stored_rank1":     stored_rank1_val,
                "recomputed_rank1": recomp_rank1_val,
                "stored_banks":     sorted(stored_banks),
                "recomputed_banks": sorted(recomp_banks),
                "extra_banks_in_stored": sorted(extra_banks),
            }

            checks.append(ValidationCheck(
                name=f"latest_{rank_type}10_{metric}",
                passed=passed,
                severity=CRITICAL,
                message=(
                    f"'{metric}' {rank_type}-10 (latest): correct"
                    if passed
                    else f"'{metric}' {rank_type}-10 (latest): mismatch — rank1_ok={rank1_ok}, set_ok={set_ok}"
                ),
                details=details,
            ))

        return checks

    # ------------------------------------------------------------------
    # Monthly rank-1 spot-check
    # ------------------------------------------------------------------

    @staticmethod
    def _validate_monthly_rank1(
        top_bottom: pl.DataFrame, master_df: pl.DataFrame
    ) -> list[ValidationCheck]:
        """
        For each (year, month, metric), verify that the stored rank-1 value
        equals the master max (for top) or min (for bottom) for that month.
        """
        checks: list[ValidationCheck] = []
        available = [
            m for m in _RANK_METRICS
            if m in master_df.columns
            and top_bottom.filter(pl.col("metric") == m).height > 0
        ]

        for metric in available:
            for rank_type in ("top", "bottom"):
                descending = rank_type == "top"
                rank1_rows = top_bottom.filter(
                    (pl.col("metric") == metric)
                    & (pl.col("rank_type") == rank_type)
                    & (pl.col("rank") == 1)
                )
                if rank1_rows.height == 0:
                    continue

                # Recompute rank-1 value for each month
                agg_expr = (
                    pl.col(metric).max().alias("r_rank1_val")
                    if descending
                    else pl.col(metric).min().alias("r_rank1_val")
                )
                master_rank1 = (
                    master_df
                    .filter(pl.col(metric).is_not_null())
                    .group_by(["year", "month"])
                    .agg(agg_expr)
                )

                comparison = (
                    rank1_rows
                    .select(["year", "month", "value"])
                    .join(master_rank1, on=["year", "month"], how="inner")
                    .with_columns(
                        (pl.col("value") - pl.col("r_rank1_val")).abs().alias("_diff")
                    )
                )
                bad      = comparison.filter(pl.col("_diff") > 1.0)
                max_diff = float(comparison["_diff"].max() or 0)
                passed   = bad.height == 0

                details: dict = {
                    "months_checked": comparison.height,
                    "max_diff": max_diff,
                }
                if not passed:
                    details["mismatch_count"] = bad.height
                    details["sample"] = (
                        bad
                        .select(["year", "month", "value", "r_rank1_val", "_diff"])
                        .sort("_diff", descending=True)
                        .head(5)
                        .to_dicts()
                    )

                checks.append(ValidationCheck(
                    name=f"monthly_{rank_type}_rank1_{metric}",
                    passed=passed,
                    severity=CRITICAL,
                    message=(
                        f"'{metric}' {rank_type} rank-1: correct for all {comparison.height} months"
                        if passed
                        else f"'{metric}' {rank_type} rank-1: mismatch in {bad.height} months (max diff={max_diff:.1f})"
                    ),
                    details=details,
                ))

        return checks
