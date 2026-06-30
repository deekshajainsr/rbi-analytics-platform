"""
productivity.py
===============
Per-bank productivity metrics: transactions per terminal, cards per terminal,
and average transaction value.

Output columns (one row per standardized_bank_name × year × month)
-------------------------------------------------------------------
standardized_bank_name, bank_category, year, month
txn_per_atm          total_txn_vol / total_atm
txn_per_pos          total_txn_vol / total_pos
cc_txn_per_atm       cc_atm_vol   / total_atm
dc_txn_per_atm       dc_atm_vol   / total_atm
cc_txn_per_pos       cc_pos_vol   / total_pos
dc_txn_per_pos       dc_pos_vol   / total_pos
cards_per_atm        total_cards  / total_atm
cards_per_pos        total_cards  / total_pos
credit_cards_per_atm credit_cards / total_atm
debit_cards_per_atm  debit_cards  / total_atm
avg_txn_val_lakh     total_txn_val_lakh / total_txn_vol
avg_cc_txn_val_lakh  cc_total_val_lakh  / cc_total_vol
avg_dc_txn_val_lakh  dc_total_val_lakh  / dc_total_vol
avg_pos_txn_val_lakh pos_txn_val_lakh   / pos_txn_vol
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import polars as pl

logger = logging.getLogger(__name__)

# (numerator, denominator, output_alias)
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


@dataclass
class ProductivityResult:
    """Result from productivity calculation."""

    by_bank: pl.DataFrame = field(default_factory=pl.DataFrame)
    rows_computed: int = 0


class ProductivityCalculator:
    """
    Computes per-bank productivity ratios for each reporting month.

    All ratios use null-safe division: if the denominator is 0 or null
    the result is null (not inf / NaN).

    Parameters
    ----------
    df:
        Analytics-ready DataFrame (bank rows only, with all derived columns).
    """

    def __init__(self, df: pl.DataFrame) -> None:
        self._df = df

    def compute(self) -> ProductivityResult:
        logger.info("Computing per-bank productivity metrics...")

        id_cols = ["standardized_bank_name", "year", "month"]
        if "bank_category" in self._df.columns:
            id_cols = ["standardized_bank_name", "bank_category", "year", "month"]

        # Collect all numerator + denominator columns we need
        needed = set(id_cols)
        for num, den, _ in _RATIO_SPECS:
            needed.add(num)
            needed.add(den)
        available = [c for c in needed if c in self._df.columns]

        df = self._df.select(available)
        df = df.with_columns(self._ratio_exprs(df))
        df = df.sort(["year", "month", "standardized_bank_name"])

        # Drop raw metric cols, keep only id + productivity cols
        prod_cols = [spec[2] for spec in _RATIO_SPECS]
        keep = [c for c in id_cols + prod_cols if c in df.columns]
        df = df.select(keep)

        result = ProductivityResult(by_bank=df, rows_computed=df.height)
        logger.info("Productivity: %d bank-month rows", result.rows_computed)
        return result

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _ratio_exprs(df: pl.DataFrame) -> list[pl.Expr]:
        exprs = []
        for num_col, den_col, alias in _RATIO_SPECS:
            if num_col not in df.columns or den_col not in df.columns:
                continue
            expr = (
                pl.when(
                    pl.col(den_col).is_not_null() & (pl.col(den_col) > 0)
                )
                .then(
                    pl.col(num_col).fill_null(0).cast(pl.Float64)
                    / pl.col(den_col).cast(pl.Float64)
                )
                .otherwise(None)
                .alias(alias)
            )
            exprs.append(expr)
        return exprs
