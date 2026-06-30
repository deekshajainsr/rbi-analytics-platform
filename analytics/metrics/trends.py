"""
trends.py
=========
Visualization-ready tidy (long-format) time series datasets.

Each output row represents one (entity, year, month, metric, value) observation.

Frames produced
---------------
system_trends:
    System-wide monthly totals in long format.
    Columns: year, month, report_date, metric, value

category_trends:
    Category-level monthly totals in long format.
    Columns: bank_category, year, month, report_date, metric, value

bank_trends:
    Per-bank monthly values in long format.
    Columns: standardized_bank_name, bank_category, year, month,
             report_date, metric, value

Metrics included
----------------
total_atm, total_pos, credit_cards, debit_cards, total_cards,
cc_total_vol, dc_total_vol, total_txn_vol,
cc_total_val_lakh, dc_total_val_lakh, total_txn_val_lakh,
atm_txn_vol, pos_txn_vol, pos_txn_val_lakh
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import polars as pl

logger = logging.getLogger(__name__)

_TREND_METRICS: tuple[str, ...] = (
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


@dataclass
class TrendsResult:
    """Result from trends calculation."""

    system_trends: pl.DataFrame = field(default_factory=pl.DataFrame)
    category_trends: pl.DataFrame = field(default_factory=pl.DataFrame)
    bank_trends: pl.DataFrame = field(default_factory=pl.DataFrame)


class TrendsCalculator:
    """
    Produces long-format time series DataFrames suitable for charting.

    Parameters
    ----------
    df:
        Analytics-ready DataFrame (bank rows only, with derived columns).
    kpi_monthly:
        Output of KPICalculator — already aggregated system monthly totals.
        If provided, used for system_trends to avoid re-aggregating.
    kpi_by_category:
        Output of KPICalculator — category-level monthly totals.
        If provided, used for category_trends.
    """

    def __init__(
        self,
        df: pl.DataFrame,
        kpi_monthly: pl.DataFrame | None = None,
        kpi_by_category: pl.DataFrame | None = None,
    ) -> None:
        self._df = df
        self._kpi_monthly = kpi_monthly
        self._kpi_by_category = kpi_by_category

    def compute(self) -> TrendsResult:
        logger.info("Computing trend datasets (long format)...")

        system_trends   = self._system_trends()
        category_trends = self._category_trends()
        bank_trends     = self._bank_trends()

        result = TrendsResult(
            system_trends=system_trends,
            category_trends=category_trends,
            bank_trends=bank_trends,
        )
        logger.info(
            "Trends: %d system rows, %d category rows, %d bank rows",
            system_trends.height, category_trends.height, bank_trends.height,
        )
        return result

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _add_report_date(self, df: pl.DataFrame) -> pl.DataFrame:
        """Add report_date column (first day of month) if absent."""
        if "report_date" in df.columns:
            return df
        month_padded = (
            pl.when(pl.col("month") < 10)
            .then(pl.lit("0") + pl.col("month").cast(pl.Utf8))
            .otherwise(pl.col("month").cast(pl.Utf8))
        )
        date_str = pl.col("year").cast(pl.Utf8) + pl.lit("-") + month_padded + pl.lit("-01")
        return df.with_columns(
            date_str.str.to_date("%Y-%m-%d").alias("report_date")
        )

    def _melt_metrics(
        self,
        df: pl.DataFrame,
        id_vars: list[str],
        rename_map: dict[str, str] | None = None,
    ) -> pl.DataFrame:
        """
        Pivot metric columns to long format.

        rename_map optionally renames metric columns before melting
        (e.g. total_credit_cards → credit_cards for consistency).
        """
        available_metrics: list[str] = []
        for m in _TREND_METRICS:
            actual = rename_map.get(m, m) if rename_map else m
            if actual in df.columns:
                available_metrics.append(actual)

        if rename_map:
            rev = {v: k for k, v in rename_map.items() if v in df.columns}
            if rev:
                df = df.rename(rev)
            available_metrics = [m for m in _TREND_METRICS if m in df.columns]

        value_vars = [m for m in available_metrics if m in df.columns]
        id_vars_present = [c for c in id_vars if c in df.columns]

        return (
            df.select(id_vars_present + value_vars)
            .unpivot(
                on=value_vars,
                index=id_vars_present,
                variable_name="metric",
                value_name="value",
            )
            .filter(pl.col("value").is_not_null())
            .sort(id_vars_present + ["metric"])
        )

    def _system_trends(self) -> pl.DataFrame:
        if self._kpi_monthly is not None and self._kpi_monthly.height > 0:
            src = self._kpi_monthly
        else:
            # Re-aggregate from raw
            metric_cols = [m for m in _TREND_METRICS if m in self._df.columns]
            src = (
                self._df
                .group_by(["year", "month"])
                .agg([pl.col(m).sum().alias(m) for m in metric_cols])
                .sort(["year", "month"])
            )

        src = self._add_report_date(src)

        # KPI output renames credit/debit_cards → total_credit/debit_cards
        rename_map = {
            "credit_cards": "total_credit_cards",
            "debit_cards":  "total_debit_cards",
        }
        return self._melt_metrics(src, ["year", "month", "report_date"], rename_map)

    def _category_trends(self) -> pl.DataFrame:
        if self._kpi_by_category is not None and self._kpi_by_category.height > 0:
            src = self._kpi_by_category
        else:
            if "bank_category" not in self._df.columns:
                return pl.DataFrame()
            metric_cols = [m for m in _TREND_METRICS if m in self._df.columns]
            src = (
                self._df
                .filter(pl.col("bank_category").is_not_null())
                .group_by(["bank_category", "year", "month"])
                .agg([pl.col(m).sum().alias(m) for m in metric_cols])
                .sort(["bank_category", "year", "month"])
            )

        src = self._add_report_date(src)
        rename_map = {
            "credit_cards": "total_credit_cards",
            "debit_cards":  "total_debit_cards",
        }
        return self._melt_metrics(
            src, ["bank_category", "year", "month", "report_date"], rename_map
        )

    def _bank_trends(self) -> pl.DataFrame:
        id_cols = ["standardized_bank_name", "year", "month"]
        if "bank_category" in self._df.columns:
            id_cols = ["standardized_bank_name", "bank_category", "year", "month"]

        src = self._add_report_date(self._df)
        return self._melt_metrics(src, id_cols + ["report_date"])
