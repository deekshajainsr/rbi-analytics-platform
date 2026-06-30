"""
filters.py
==========
Foundation layer for the analytics engine.

Responsibilities
----------------
* Load and validate the master Parquet file.
* Filter to bank rows only (row_type == 'bank').
* Add derived analytical columns used by every calculator.
* Expose convenience filters (category, bank name, date range).

Derived columns added
---------------------
total_atm         onsite + offsite ATM/CRM count
total_pos         pos_count (Schema_A) or pos_online + pos_offline (Schema_B/C)
credit_cards      alias of credit_cards_outstanding
debit_cards       alias of debit_cards_outstanding
total_cards       credit_cards + debit_cards
cc_total_vol      sum of all CC transaction volumes across channels
cc_total_val_lakh sum of all CC transaction values (Rupees Lakh)
dc_total_vol      sum of all DC transaction volumes across channels
dc_total_val_lakh sum of all DC transaction values (Rupees Lakh)
total_txn_vol     cc_total_vol + dc_total_vol
total_txn_val_lakh cc_total_val_lakh + dc_total_val_lakh
atm_txn_vol       ATM-channel transaction volume (CC + DC ATM cols)
pos_txn_vol       POS-channel transaction volume (CC + DC POS cols)
pos_txn_val_lakh  POS-channel transaction value (Rupees Lakh)
"""

from __future__ import annotations

import logging
from pathlib import Path

import polars as pl

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Derived column expressions  (applied in order — _PASS2 may reference _PASS1)
# ---------------------------------------------------------------------------

_PASS1: list[pl.Expr] = [
    # ── Infrastructure ────────────────────────────────────────────────
    (
        pl.col("atm_crm_onsite").fill_null(0) +
        pl.col("atm_crm_offsite").fill_null(0)
    ).alias("total_atm"),

    pl.when(pl.col("pos_count").is_not_null())
    .then(pl.col("pos_count"))
    .otherwise(
        pl.col("pos_online").fill_null(0) + pl.col("pos_offline").fill_null(0)
    ).alias("total_pos"),

    pl.col("credit_cards_outstanding").alias("credit_cards"),
    pl.col("debit_cards_outstanding").alias("debit_cards"),

    # ── Credit Card transactions ──────────────────────────────────────
    # Schema_A: cc_pos, cc_online, cc_other, cc_atm_withdraw (cc_atm_txn=null)
    # Schema_B/C: cc_pos, cc_atm_txn (rest=null)
    (
        pl.col("cc_pos_txn_vol").fill_null(0) +
        pl.col("cc_online_txn_vol").fill_null(0) +
        pl.col("cc_other_txn_vol").fill_null(0) +
        pl.col("cc_atm_withdraw_vol").fill_null(0) +
        pl.col("cc_atm_txn_vol").fill_null(0)
    ).alias("cc_total_vol"),

    (
        pl.col("cc_pos_txn_val_lakh").fill_null(0) +
        pl.col("cc_online_txn_val_lakh").fill_null(0) +
        pl.col("cc_other_txn_val_lakh").fill_null(0) +
        pl.col("cc_atm_withdraw_val_lakh").fill_null(0) +
        pl.col("cc_atm_txn_val_lakh").fill_null(0)
    ).alias("cc_total_val_lakh"),

    # CC channel splits (for productivity)
    (
        pl.col("cc_atm_withdraw_vol").fill_null(0) +
        pl.col("cc_atm_txn_vol").fill_null(0)
    ).alias("cc_atm_vol"),

    pl.col("cc_pos_txn_vol").fill_null(0).alias("cc_pos_vol"),
    pl.col("cc_pos_txn_val_lakh").fill_null(0).alias("cc_pos_val_lakh"),

    # ── Debit Card transactions ───────────────────────────────────────
    (
        pl.col("dc_pos_txn_vol").fill_null(0) +
        pl.col("dc_online_txn_vol").fill_null(0) +
        pl.col("dc_other_txn_vol").fill_null(0) +
        pl.col("dc_atm_withdraw_vol").fill_null(0) +
        pl.col("dc_pos_withdraw_vol").fill_null(0) +
        pl.col("dc_atm_txn_vol").fill_null(0)
    ).alias("dc_total_vol"),

    (
        pl.col("dc_pos_txn_val_lakh").fill_null(0) +
        pl.col("dc_online_txn_val_lakh").fill_null(0) +
        pl.col("dc_other_txn_val_lakh").fill_null(0) +
        pl.col("dc_atm_withdraw_val_lakh").fill_null(0) +
        pl.col("dc_pos_withdraw_val_lakh").fill_null(0) +
        pl.col("dc_atm_txn_val_lakh").fill_null(0)
    ).alias("dc_total_val_lakh"),

    # DC channel splits
    (
        pl.col("dc_atm_withdraw_vol").fill_null(0) +
        pl.col("dc_atm_txn_vol").fill_null(0)
    ).alias("dc_atm_vol"),

    pl.col("dc_pos_txn_vol").fill_null(0).alias("dc_pos_vol"),
    pl.col("dc_pos_txn_val_lakh").fill_null(0).alias("dc_pos_val_lakh"),
]

_PASS2: list[pl.Expr] = [
    # Totals across CC + DC
    (pl.col("cc_total_vol") + pl.col("dc_total_vol")).alias("total_txn_vol"),
    (pl.col("cc_total_val_lakh") + pl.col("dc_total_val_lakh")).alias("total_txn_val_lakh"),
    (pl.col("cc_atm_vol") + pl.col("dc_atm_vol")).alias("atm_txn_vol"),
    (pl.col("cc_pos_vol") + pl.col("dc_pos_vol")).alias("pos_txn_vol"),
    (pl.col("cc_pos_val_lakh") + pl.col("dc_pos_val_lakh")).alias("pos_txn_val_lakh"),
    (pl.col("credit_cards").fill_null(0) + pl.col("debit_cards").fill_null(0)).alias("total_cards"),
]

# Column group for easy reference
KEY_METRICS: tuple[str, ...] = (
    "total_atm",
    "total_pos",
    "credit_cards",
    "debit_cards",
    "cc_total_vol",
    "dc_total_vol",
    "cc_total_val_lakh",
    "dc_total_val_lakh",
    "total_txn_vol",
    "total_txn_val_lakh",
)


# ---------------------------------------------------------------------------
# DataFilter
# ---------------------------------------------------------------------------

class DataFilter:
    """
    Loads and prepares the master dataset for analytics.

    Usage::

        df = DataFilter.load_and_prepare(Path("data/master/master_bank_statistics.parquet"))
        df_psb = DataFilter.filter_category(df, ["Public Sector"])
    """

    @staticmethod
    def load_and_prepare(path: Path) -> pl.DataFrame:
        """
        Read master Parquet, keep bank rows, sort, and add derived columns.

        Returns an analytics-ready DataFrame with all KEY_METRICS columns.
        """
        df = pl.read_parquet(str(path))
        logger.info("Loaded master dataset: %d rows × %d cols", len(df), len(df.columns))

        df = (
            df
            .filter(pl.col("row_type") == "bank")
            .sort(["standardized_bank_name", "year", "month"])
        )
        logger.info("Bank rows after filter: %d", len(df))

        df = df.with_columns(_PASS1).with_columns(_PASS2)
        logger.debug("Derived columns added: %s", [e.meta.output_name() for e in _PASS1 + _PASS2])
        return df

    @staticmethod
    def filter_category(
        df: pl.DataFrame, categories: list[str]
    ) -> pl.DataFrame:
        """Keep only rows whose bank_category is in *categories*."""
        return df.filter(pl.col("bank_category").is_in(categories))

    @staticmethod
    def filter_banks(
        df: pl.DataFrame, bank_names: list[str]
    ) -> pl.DataFrame:
        """Keep only rows for the specified standardized bank names."""
        return df.filter(pl.col("standardized_bank_name").is_in(bank_names))

    @staticmethod
    def filter_date_range(
        df: pl.DataFrame,
        start: tuple[int, int],   # (year, month)
        end: tuple[int, int],
    ) -> pl.DataFrame:
        """Keep rows where (year, month) is within [start, end] inclusive."""
        s_yr, s_mo = start
        e_yr, e_mo = end
        return df.filter(
            (pl.col("year") * 100 + pl.col("month")).is_between(
                s_yr * 100 + s_mo,
                e_yr * 100 + e_mo,
            )
        )
