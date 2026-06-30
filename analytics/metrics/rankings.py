"""
rankings.py
===========
Bank rankings across multiple dimensions and time slices.

Output frames
-------------
top_bottom:
    Top-10 and Bottom-10 banks per metric per month.
    Columns: metric, rank_type ('top'|'bottom'), rank, year, month,
             standardized_bank_name, bank_category, value

latest_snapshot:
    Single-month snapshot (most recent month in data) rankings:
    largest ATM issuer, largest POS issuer, largest card issuer.
    Same columns as top_bottom but for the latest month only.

fastest_growing:
    Top-10 fastest-growing banks by YoY % for each metric,
    for the latest month that has YoY data.
    Columns: metric, rank, year, month,
             standardized_bank_name, bank_category,
             value, yoy_pct
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import polars as pl

logger = logging.getLogger(__name__)

# Metrics ranked in top/bottom tables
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


@dataclass
class RankingsResult:
    """Result from rankings calculation."""

    top_bottom: pl.DataFrame = field(default_factory=pl.DataFrame)
    latest_snapshot: pl.DataFrame = field(default_factory=pl.DataFrame)
    fastest_growing: pl.DataFrame = field(default_factory=pl.DataFrame)


class RankingsCalculator:
    """
    Computes bank rankings.

    Parameters
    ----------
    df:
        Analytics-ready DataFrame (bank rows only, with derived columns).
    growth_periodic:
        Output of GrowthCalculator.compute().periodic — needed for YoY ranks.
        Pass None to skip fastest-growing rankings.
    """

    def __init__(
        self,
        df: pl.DataFrame,
        growth_periodic: pl.DataFrame | None = None,
    ) -> None:
        self._df = df
        self._growth = growth_periodic

    def compute(self) -> RankingsResult:
        logger.info("Computing bank rankings...")

        top_bottom = self._top_bottom_monthly()
        latest_snapshot = self._latest_snapshot()
        fastest_growing = self._fastest_growing() if self._growth is not None else pl.DataFrame()

        result = RankingsResult(
            top_bottom=top_bottom,
            latest_snapshot=latest_snapshot,
            fastest_growing=fastest_growing,
        )
        logger.info(
            "Rankings: %d top-bottom rows, %d snapshot rows, %d fastest-growing rows",
            top_bottom.height, latest_snapshot.height, fastest_growing.height,
        )
        return result

    # ------------------------------------------------------------------
    # Top / Bottom per metric per month
    # ------------------------------------------------------------------

    def _top_bottom_monthly(self) -> pl.DataFrame:
        available = [m for m in _RANK_METRICS if m in self._df.columns]
        id_cols = ["standardized_bank_name", "year", "month"]
        if "bank_category" in self._df.columns:
            id_cols = ["standardized_bank_name", "bank_category", "year", "month"]

        frames: list[pl.DataFrame] = []

        for metric in available:
            cols = [c for c in id_cols if c in self._df.columns] + [metric]
            base = self._df.select(cols).filter(pl.col(metric).is_not_null())

            for rank_type in ("top", "bottom"):
                descending = rank_type == "top"
                ranked = (
                    base
                    .sort(["year", "month", metric], descending=[False, False, descending])
                    .with_columns(
                        pl.col(metric)
                        .rank(method="ordinal", descending=descending)
                        .over(["year", "month"])
                        .alias("rank")
                    )
                    .filter(pl.col("rank") <= _TOP_N)
                    .with_columns([
                        pl.lit(metric).alias("metric"),
                        pl.lit(rank_type).alias("rank_type"),
                        pl.col(metric).alias("value"),
                    ])
                    .drop(metric)
                )
                frames.append(ranked)

        if not frames:
            return pl.DataFrame()

        out = (
            pl.concat(frames, how="diagonal_relaxed")
            .select([
                "metric", "rank_type", "rank", "year", "month",
                "standardized_bank_name",
                *([c for c in ["bank_category"] if c in frames[0].columns]),
                "value",
            ])
            .sort(["metric", "rank_type", "year", "month", "rank"])
        )
        return out

    # ------------------------------------------------------------------
    # Latest-month snapshot
    # ------------------------------------------------------------------

    def _latest_snapshot(self) -> pl.DataFrame:
        latest_year  = self._df["year"].max()
        latest_month = (
            self._df
            .filter(pl.col("year") == latest_year)
            ["month"]
            .max()
        )

        snap = self._df.filter(
            (pl.col("year") == latest_year) & (pl.col("month") == latest_month)
        )

        available = [m for m in _RANK_METRICS if m in snap.columns]
        id_cols = ["standardized_bank_name", "year", "month"]
        if "bank_category" in snap.columns:
            id_cols = ["standardized_bank_name", "bank_category", "year", "month"]

        frames: list[pl.DataFrame] = []
        for metric in available:
            cols = [c for c in id_cols if c in snap.columns] + [metric]
            base = snap.select(cols).filter(pl.col(metric).is_not_null())

            for rank_type in ("top", "bottom"):
                descending = rank_type == "top"
                ranked = (
                    base
                    .sort(metric, descending=descending)
                    .with_columns(
                        pl.int_range(1, pl.len() + 1).alias("rank")
                    )
                    .filter(pl.col("rank") <= _TOP_N)
                    .with_columns([
                        pl.lit(metric).alias("metric"),
                        pl.lit(rank_type).alias("rank_type"),
                        pl.col(metric).alias("value"),
                    ])
                    .drop(metric)
                )
                frames.append(ranked)

        if not frames:
            return pl.DataFrame()

        return (
            pl.concat(frames, how="diagonal_relaxed")
            .sort(["metric", "rank_type", "rank"])
        )

    # ------------------------------------------------------------------
    # Fastest growing (YoY)
    # ------------------------------------------------------------------

    def _fastest_growing(self) -> pl.DataFrame:
        if self._growth is None or self._growth.height == 0:
            return pl.DataFrame()

        g = self._growth
        yoy_cols = [c for c in g.columns if c.endswith("_yoy_pct")]
        if not yoy_cols:
            return pl.DataFrame()

        # Use the most recent month that has at least one YoY value
        g_with_any = g.filter(
            pl.any_horizontal([pl.col(c).is_not_null() for c in yoy_cols])
        )
        if g_with_any.height == 0:
            return pl.DataFrame()

        latest_year  = g_with_any["year"].max()
        latest_month = (
            g_with_any.filter(pl.col("year") == latest_year)["month"].max()
        )

        snap = g_with_any.filter(
            (pl.col("year") == latest_year) & (pl.col("month") == latest_month)
        )

        id_cols = ["standardized_bank_name", "year", "month"]
        if "bank_category" in snap.columns:
            id_cols = ["standardized_bank_name", "bank_category", "year", "month"]

        frames: list[pl.DataFrame] = []
        for yoy_col in yoy_cols:
            # Strip '_yoy_pct' to get the underlying metric name
            metric = yoy_col[: -len("_yoy_pct")]
            val_col = metric if metric in snap.columns else None

            cols = [c for c in id_cols if c in snap.columns] + [yoy_col]
            if val_col and val_col in snap.columns:
                cols.append(val_col)

            base = snap.select(cols).filter(pl.col(yoy_col).is_not_null())
            if base.height == 0:
                continue

            ranked = (
                base
                .sort(yoy_col, descending=True)
                .with_columns(pl.int_range(1, pl.len() + 1).alias("rank"))
                .filter(pl.col("rank") <= _TOP_N)
                .with_columns([
                    pl.lit(metric).alias("metric"),
                    pl.col(yoy_col).alias("yoy_pct"),
                    *(
                        [pl.col(val_col).alias("value")]
                        if val_col and val_col in base.columns else []
                    ),
                ])
                .drop([yoy_col] + ([val_col] if val_col and val_col != "value" and val_col in base.columns else []))
            )
            frames.append(ranked)

        if not frames:
            return pl.DataFrame()

        return (
            pl.concat(frames, how="diagonal_relaxed")
            .sort(["metric", "rank"])
        )
