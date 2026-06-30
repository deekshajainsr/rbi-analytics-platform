"""
market_share.py
===============
Per-bank market share calculations for ATM, POS, debit cards, and credit cards.

Market share = (bank_value / system_monthly_total) × 100

Output columns
--------------
standardized_bank_name
bank_category
year, month
atm_share_pct        share of total ATM infrastructure
pos_share_pct        share of total POS infrastructure
credit_card_share_pct
debit_card_share_pct
total_card_share_pct
txn_vol_share_pct    share of total transaction volume
txn_val_share_pct    share of total transaction value (lakh)
atm_txn_vol_share_pct
pos_txn_vol_share_pct
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import polars as pl

logger = logging.getLogger(__name__)

# (bank_col, system_col, output_alias)
_SHARE_SPECS: tuple[tuple[str, str, str], ...] = (
    ("total_atm",           "sys_total_atm",           "atm_share_pct"),
    ("total_pos",           "sys_total_pos",           "pos_share_pct"),
    ("credit_cards",        "sys_total_credit_cards",  "credit_card_share_pct"),
    ("debit_cards",         "sys_total_debit_cards",   "debit_card_share_pct"),
    ("total_cards",         "sys_total_cards",         "total_card_share_pct"),
    ("total_txn_vol",       "sys_total_txn_vol",       "txn_vol_share_pct"),
    ("total_txn_val_lakh",  "sys_total_txn_val_lakh",  "txn_val_share_pct"),
    ("atm_txn_vol",         "sys_atm_txn_vol",         "atm_txn_vol_share_pct"),
    ("pos_txn_vol",         "sys_pos_txn_vol",         "pos_txn_vol_share_pct"),
)

# Metrics to sum at system level (same column name)
_SYSTEM_SUMS: dict[str, str] = {spec[0]: spec[1] for spec in _SHARE_SPECS}


@dataclass
class MarketShareResult:
    """Result from market share calculation."""

    by_bank: pl.DataFrame = field(default_factory=pl.DataFrame)
    rows_computed: int = 0


class MarketShareCalculator:
    """
    Computes per-bank market share percentages for each month.

    Strategy
    --------
    1. Compute system-level monthly totals (sum across all banks).
    2. Join system totals back onto the per-bank rows.
    3. Divide bank value / system total × 100 for each metric.
    4. Null-safe: if system total is 0 or null → share is null.

    Parameters
    ----------
    df:
        Analytics-ready DataFrame (bank rows only, with derived columns).
    """

    def __init__(self, df: pl.DataFrame) -> None:
        self._df = df

    def compute(self) -> MarketShareResult:
        logger.info("Computing per-bank market share...")

        system_monthly = self._system_monthly_totals()
        df = self._df.join(system_monthly, on=["year", "month"], how="left")
        df = self._add_share_columns(df)

        output_cols = [
            "standardized_bank_name",
            "bank_category",
            "year",
            "month",
        ] + [spec[2] for spec in _SHARE_SPECS]

        # Only keep columns that exist (bank_category may be absent in tests)
        output_cols = [c for c in output_cols if c in df.columns]
        df = df.select(output_cols).sort(["year", "month", "standardized_bank_name"])

        result = MarketShareResult(by_bank=df, rows_computed=df.height)
        logger.info("Market share: %d bank-month rows", result.rows_computed)
        return result

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _system_monthly_totals(self) -> pl.DataFrame:
        """Sum each metric across all banks for each (year, month)."""
        agg_exprs = [
            pl.col(bank_col).sum().alias(sys_col)
            for bank_col, sys_col in _SYSTEM_SUMS.items()
        ]
        return (
            self._df
            .group_by(["year", "month"])
            .agg(agg_exprs)
        )

    @staticmethod
    def _add_share_columns(df: pl.DataFrame) -> pl.DataFrame:
        """Add share percentage columns using safe division."""
        share_exprs = []
        for bank_col, sys_col, alias in _SHARE_SPECS:
            if bank_col in df.columns and sys_col in df.columns:
                expr = (
                    pl.when(
                        pl.col(sys_col).is_not_null() & (pl.col(sys_col) > 0)
                    )
                    .then(pl.col(bank_col).fill_null(0) / pl.col(sys_col) * 100.0)
                    .otherwise(None)
                    .alias(alias)
                )
                share_exprs.append(expr)

        if share_exprs:
            df = df.with_columns(share_exprs)
        return df
