"""
growth.py
=========
Month-on-Month, Year-on-Year, CAGR, and 3-month rolling average growth metrics.

All growth rates are per bank per metric.

Output columns (one row per standardized_bank_name × year × month)
-------------------------------------------------------------------
standardized_bank_name, bank_category, year, month
<metric>_mom_pct       Month-on-Month % change vs previous calendar month
<metric>_yoy_pct       Year-on-Year % change vs same month prior year
<metric>_roll3         3-month rolling average (centred on current month)
<metric>_cagr          Annualised CAGR from first to last available observation

Where <metric> is one of: total_atm, total_pos, credit_cards, debit_cards,
total_cards, cc_total_vol, dc_total_vol, total_txn_vol,
cc_total_val_lakh, dc_total_val_lakh, total_txn_val_lakh

CAGR frame: one row per (standardized_bank_name, metric) — separate DataFrame.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import polars as pl

logger = logging.getLogger(__name__)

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


@dataclass
class GrowthResult:
    """Results from growth calculations."""

    periodic: pl.DataFrame = field(default_factory=pl.DataFrame)  # MoM, YoY, rolling
    cagr: pl.DataFrame = field(default_factory=pl.DataFrame)       # per bank per metric
    rows_computed: int = 0


class GrowthCalculator:
    """
    Computes growth metrics for each bank across months.

    MoM / YoY strategy
    ------------------
    We use an explicit self-join rather than `shift().over()` so that gaps
    in reporting months (e.g. a bank absent for one month) don't produce
    incorrect growth figures.

    Parameters
    ----------
    df:
        Analytics-ready DataFrame (bank rows only, derived columns present).
    """

    def __init__(self, df: pl.DataFrame) -> None:
        self._df = df

    def compute(self) -> GrowthResult:
        logger.info("Computing growth metrics (MoM, YoY, rolling-3)...")
        periodic = self._compute_periodic()

        logger.info("Computing CAGR per bank per metric...")
        cagr = self._compute_cagr()

        result = GrowthResult(
            periodic=periodic,
            cagr=cagr,
            rows_computed=periodic.height,
        )
        logger.info(
            "Growth: %d periodic rows, %d CAGR rows",
            periodic.height, cagr.height,
        )
        return result

    # ------------------------------------------------------------------
    # Periodic (MoM, YoY, rolling-3)
    # ------------------------------------------------------------------

    def _compute_periodic(self) -> pl.DataFrame:
        base_cols = ["standardized_bank_name", "year", "month"] + list(_GROWTH_METRICS)
        if "bank_category" in self._df.columns:
            base_cols = ["standardized_bank_name", "bank_category", "year", "month"] + list(_GROWTH_METRICS)

        df = self._df.select([c for c in base_cols if c in self._df.columns])

        # -- Rolling 3-month average (sort per bank, window=3) ----------
        df = df.sort(["standardized_bank_name", "year", "month"])
        roll_exprs = [
            pl.col(m)
            .rolling_mean(window_size=3, min_periods=1)
            .over("standardized_bank_name")
            .alias(f"{m}_roll3")
            for m in _GROWTH_METRICS
            if m in df.columns
        ]
        df = df.with_columns(roll_exprs)

        # -- MoM: join previous calendar month ---------------------------
        df = self._join_prior(df, shift_months=1, suffix="_prev1m")
        mom_exprs = self._pct_change_exprs(_GROWTH_METRICS, "_prev1m", "_mom_pct", df)
        df = df.with_columns(mom_exprs)
        prev1m_cols = [c for c in df.columns if c.endswith("_prev1m")]
        df = df.drop(prev1m_cols)

        # -- YoY: join same month prior year -----------------------------
        df = self._join_prior(df, shift_months=12, suffix="_prev12m")
        yoy_exprs = self._pct_change_exprs(_GROWTH_METRICS, "_prev12m", "_yoy_pct", df)
        df = df.with_columns(yoy_exprs)
        prev12m_cols = [c for c in df.columns if c.endswith("_prev12m")]
        df = df.drop(prev12m_cols)

        return df

    def _join_prior(
        self, df: pl.DataFrame, shift_months: int, suffix: str
    ) -> pl.DataFrame:
        """
        Self-join to bring in metric values from *shift_months* ago.

        We compute the target (year, month) in Polars integer arithmetic:
          ym = year * 12 + (month - 1)  → prev_ym = ym - shift_months
          prev_year  = prev_ym // 12
          prev_month = prev_ym % 12 + 1
        """
        # Build the lookup table: just bank + year + month + metrics
        metric_cols = [m for m in _GROWTH_METRICS if m in df.columns]
        lookup = df.select(
            ["standardized_bank_name", "year", "month"] + metric_cols
        ).rename({m: f"{m}{suffix}" for m in metric_cols})

        # Add prev year/month to df
        df = df.with_columns([
            (
                (pl.col("year") * 12 + (pl.col("month") - 1) - shift_months) // 12
            ).alias("_prev_year"),
            (
                (pl.col("year") * 12 + (pl.col("month") - 1) - shift_months) % 12 + 1
            ).alias("_prev_month"),
        ])

        df = df.join(
            lookup,
            left_on=["standardized_bank_name", "_prev_year", "_prev_month"],
            right_on=["standardized_bank_name", "year", "month"],
            how="left",
        ).drop(["_prev_year", "_prev_month"])

        return df

    @staticmethod
    def _pct_change_exprs(
        metrics: tuple[str, ...],
        prev_suffix: str,
        out_suffix: str,
        df: pl.DataFrame,
    ) -> list[pl.Expr]:
        exprs = []
        for m in metrics:
            curr_col = m
            prev_col = f"{m}{prev_suffix}"
            if curr_col not in df.columns or prev_col not in df.columns:
                continue
            expr = (
                pl.when(
                    pl.col(prev_col).is_not_null() & (pl.col(prev_col) != 0)
                )
                .then(
                    (pl.col(curr_col).fill_null(0) - pl.col(prev_col))
                    / pl.col(prev_col).abs()
                    * 100.0
                )
                .otherwise(None)
                .alias(f"{m}{out_suffix}")
            )
            exprs.append(expr)
        return exprs

    # ------------------------------------------------------------------
    # CAGR
    # ------------------------------------------------------------------

    def _compute_cagr(self) -> pl.DataFrame:
        """
        CAGR = (last_value / first_value) ^ (1 / years_elapsed) - 1

        Produces a long-format DataFrame:
            standardized_bank_name | metric | first_ym | last_ym | cagr_pct
        """
        metric_cols = [m for m in _GROWTH_METRICS if m in self._df.columns]
        if not metric_cols:
            return pl.DataFrame()

        df = self._df.sort(["standardized_bank_name", "year", "month"])

        # Integer year-month for elapsed years computation
        df = df.with_columns(
            (pl.col("year") + (pl.col("month") - 1) / 12.0).alias("_ym_float")
        )

        agg_exprs = (
            [pl.col("_ym_float").first().alias("first_ym_float")]
            + [pl.col("_ym_float").last().alias("last_ym_float")]
            + [pl.col(m).filter(pl.col(m).is_not_null()).first().alias(f"{m}_first")
               for m in metric_cols]
            + [pl.col(m).filter(pl.col(m).is_not_null()).last().alias(f"{m}_last")
               for m in metric_cols]
            + [pl.col("year").first().alias("first_year")]
            + [pl.col("month").first().alias("first_month")]
            + [pl.col("year").last().alias("last_year")]
            + [pl.col("month").last().alias("last_month")]
        )

        agg = (
            df
            .group_by("standardized_bank_name")
            .agg(agg_exprs)
        )

        rows = []
        for row in agg.iter_rows(named=True):
            bank = row["standardized_bank_name"]
            years_elapsed = row["last_ym_float"] - row["first_ym_float"]
            first_ym = f"{row['first_year']:04d}-{row['first_month']:02d}"
            last_ym  = f"{row['last_year']:04d}-{row['last_month']:02d}"

            for m in metric_cols:
                v0 = row.get(f"{m}_first")
                v1 = row.get(f"{m}_last")

                cagr = None
                if (
                    v0 is not None and v1 is not None
                    and v0 > 0 and v1 > 0
                    and years_elapsed > 0
                ):
                    cagr = (v1 / v0) ** (1.0 / years_elapsed) - 1.0
                    cagr *= 100.0  # express as %

                rows.append({
                    "standardized_bank_name": bank,
                    "metric": m,
                    "first_ym": first_ym,
                    "last_ym": last_ym,
                    "years_elapsed": years_elapsed,
                    "cagr_pct": cagr,
                })

        if not rows:
            return pl.DataFrame()

        return pl.DataFrame(rows).sort(["standardized_bank_name", "metric"])
