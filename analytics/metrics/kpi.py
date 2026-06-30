"""
kpi.py
======
System-level and category-level KPI aggregations.

Outputs
-------
kpi_monthly : one row per (year, month) — system-wide totals
kpi_category : one row per (bank_category, year, month) — category breakdowns

Columns produced (both frames share the same metric columns)
------------------------------------------------------------
total_banks          count of distinct banks reporting that month
total_atm            sum of total_atm
total_pos            sum of total_pos
total_credit_cards   sum of credit_cards
total_debit_cards    sum of debit_cards
total_cards          sum of total_cards
cc_total_vol         sum of cc_total_vol
dc_total_vol         sum of dc_total_vol
total_txn_vol        sum of total_txn_vol
cc_total_val_lakh    sum of cc_total_val_lakh
dc_total_val_lakh    sum of dc_total_val_lakh
total_txn_val_lakh   sum of total_txn_val_lakh
atm_txn_vol          sum of atm_txn_vol
pos_txn_vol          sum of pos_txn_vol
pos_txn_val_lakh     sum of pos_txn_val_lakh
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import polars as pl

logger = logging.getLogger(__name__)

# Metric columns that are summed across banks
_SUM_METRICS: tuple[str, ...] = (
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

# Rename map: derived col → output col name
_RENAME: dict[str, str] = {
    "credit_cards": "total_credit_cards",
    "debit_cards":  "total_debit_cards",
}


@dataclass
class KPIResult:
    """Results from KPI calculation."""

    monthly: pl.DataFrame = field(default_factory=pl.DataFrame)
    by_category: pl.DataFrame = field(default_factory=pl.DataFrame)
    months_computed: int = 0
    categories_computed: list[str] = field(default_factory=list)


class KPICalculator:
    """
    Computes system-level and category-level KPIs from the analytics-ready
    bank DataFrame (output of DataFilter.load_and_prepare).

    Parameters
    ----------
    df:
        Analytics-ready DataFrame (bank rows only, with all derived columns).
    """

    def __init__(self, df: pl.DataFrame) -> None:
        self._df = df

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def compute(self) -> KPIResult:
        """Compute all KPI frames and return a KPIResult."""
        logger.info("Computing system-level monthly KPIs...")
        monthly = self._monthly_system()

        logger.info("Computing category-level monthly KPIs...")
        by_category = self._monthly_by_category()

        result = KPIResult(
            monthly=monthly,
            by_category=by_category,
            months_computed=monthly.height,
            categories_computed=by_category["bank_category"].unique().sort().to_list()
            if by_category.height > 0 else [],
        )
        logger.info(
            "KPIs: %d system months, %d category-month rows",
            result.months_computed,
            by_category.height,
        )
        return result

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _monthly_system(self) -> pl.DataFrame:
        """Aggregate all banks → one row per (year, month)."""
        sum_exprs = [pl.col(m).sum().alias(m) for m in _SUM_METRICS]

        df = (
            self._df
            .group_by(["year", "month"])
            .agg(
                [pl.col("standardized_bank_name").n_unique().alias("total_banks")]
                + sum_exprs
            )
            .sort(["year", "month"])
            .rename(_RENAME)
        )
        return df

    def _monthly_by_category(self) -> pl.DataFrame:
        """Aggregate banks → one row per (bank_category, year, month)."""
        if "bank_category" not in self._df.columns:
            logger.warning("bank_category column missing; skipping category KPIs")
            return pl.DataFrame()

        sum_exprs = [pl.col(m).sum().alias(m) for m in _SUM_METRICS]

        df = (
            self._df
            .filter(pl.col("bank_category").is_not_null())
            .group_by(["bank_category", "year", "month"])
            .agg(
                [pl.col("standardized_bank_name").n_unique().alias("total_banks")]
                + sum_exprs
            )
            .sort(["bank_category", "year", "month"])
            .rename(_RENAME)
        )
        return df
