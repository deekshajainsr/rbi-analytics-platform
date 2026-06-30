"""
value_cleaner.py
================
Step 1 & 2 of the cleaning pipeline:
  - Trim whitespace from all String columns (leading/trailing/internal/tabs/newlines).
  - Replace null-like sentinel strings with proper None.
  - Classify each row as one of: bank | section_header | total | footnote | empty.

No type conversion happens here — all columns remain pl.String.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

import polars as pl

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Null-like sentinel strings (case-insensitive, after whitespace trim)
# ---------------------------------------------------------------------------

_NULL_SENTINELS: frozenset[str] = frozenset({
    "", "-", "--", "---", "na", "n/a", "null", "nil", "none", "nan",
})

# ---------------------------------------------------------------------------
# Row classification constants
# ---------------------------------------------------------------------------

# Values in bank_name that indicate a sub-table section header (Schema_B/C)
_SECTION_HEADER_NAMES: frozenset[str] = frozenset({
    "scheduled commercial banks",
    "public sector banks",
    "private sector banks",
    "foreign banks",
    "payment banks",
    "small finance banks",
    "local area banks",
    "regional rural banks",
})

# bank_name prefixes that signal a footnote row
_FOOTNOTE_BANK_PREFIXES: tuple[str, ...] = (
    "number of ",
    "total number of ",
    "total value of ",
    "the data",
    "note:",
    "source:",
    "p-",
    "*",
)

# serial_no values / prefixes that signal a total or footnote row
_TOTAL_SERIAL_VALUES: frozenset[str] = frozenset({"total"})
_FOOTNOTE_SERIAL_PREFIXES: tuple[str, ...] = (
    "total number of ",
    "total value of ",
    "the data",
    "note:",
    "number of ",
)


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class ValueCleanResult:
    """Statistics from the ValueCleaner pass."""

    null_replacements: int = 0
    whitespace_normalizations: int = 0
    row_type_counts: dict[str, int] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# ValueCleaner
# ---------------------------------------------------------------------------

class ValueCleaner:
    """
    Applies two passes to a standardised canonical DataFrame (all pl.String):

    Pass 1 — Text normalisation
        Trim whitespace and replace null-sentinel strings with None.

    Pass 2 — Row classification
        Add a ``row_type`` column: "bank" | "section_header" | "total"
        | "footnote" | "empty".
    """

    STRING_COLS: tuple[str, ...] = (
        "manifest_key", "year", "month", "source_schema",
        "serial_no", "bank_name",
        "atm_crm_onsite", "atm_crm_offsite", "pos_count",
        "pos_online", "pos_offline", "micro_atm", "bharat_qr", "upi_qr",
        "credit_cards_outstanding", "debit_cards_outstanding",
        "cc_pos_txn_vol", "cc_pos_txn_val_rs000", "cc_pos_txn_val_lakh",
        "cc_online_txn_vol", "cc_online_txn_val_rs000",
        "cc_other_txn_vol", "cc_other_txn_val_rs000",
        "cc_atm_withdraw_vol", "cc_atm_withdraw_val_rs000",
        "cc_atm_txn_vol", "cc_atm_txn_val_lakh",
        "dc_pos_txn_vol", "dc_pos_txn_val_rs000", "dc_pos_txn_val_lakh",
        "dc_online_txn_vol", "dc_online_txn_val_rs000",
        "dc_other_txn_vol", "dc_other_txn_val_rs000",
        "dc_atm_withdraw_vol", "dc_atm_withdraw_val_rs000",
        "dc_pos_withdraw_vol", "dc_pos_withdraw_val_rs000",
        "dc_atm_txn_vol", "dc_atm_txn_val_lakh",
    )

    def clean(
        self, df: pl.DataFrame, label: str = ""
    ) -> tuple[pl.DataFrame, ValueCleanResult]:
        """
        Apply whitespace normalisation, null-sentinel replacement, and
        row classification.

        Returns ``(cleaned_df, result_stats)``.
        """
        result = ValueCleanResult()
        df, result = self._normalise_text(df, result)
        df, result = self._classify_rows(df, result)
        logger.debug(
            "%s: null replacements=%d  whitespace normalizations=%d  row_types=%s",
            label, result.null_replacements, result.whitespace_normalizations,
            result.row_type_counts,
        )
        return df, result

    # ------------------------------------------------------------------
    # Pass 1: Text normalisation
    # ------------------------------------------------------------------

    def _normalise_text(
        self, df: pl.DataFrame, result: ValueCleanResult
    ) -> tuple[pl.DataFrame, ValueCleanResult]:
        exprs: list[pl.Expr] = []

        for col in df.columns:
            if df[col].dtype != pl.String:
                exprs.append(pl.col(col))
                continue

            cleaned = (
                pl.col(col)
                .str.strip_chars()                            # leading/trailing ws
                .str.replace_all(r"[ \t\r\n]+", " ")        # internal runs
            )
            # Null sentinels: after stripping, if the value (lowercase) is in
            # the sentinel set → replace with None
            cleaned = (
                pl.when(
                    cleaned.str.to_lowercase().is_in(list(_NULL_SENTINELS))
                    | cleaned.is_null()
                )
                .then(pl.lit(None, dtype=pl.String))
                .otherwise(cleaned)
                .alias(col)
            )
            exprs.append(cleaned)

        df_new = df.select(exprs)

        # Count changes
        for col in df.columns:
            if df[col].dtype == pl.String:
                before = df[col].null_count()
                after  = df_new[col].null_count()
                if after > before:
                    result.null_replacements += after - before
                # Whitespace changes
                changed = (
                    df[col].is_not_null() & df_new[col].is_not_null()
                    & (df[col] != df_new[col])
                ).sum()
                if isinstance(changed, (int, float)) and changed > 0:
                    result.whitespace_normalizations += int(changed)

        return df_new, result

    # ------------------------------------------------------------------
    # Pass 2: Row classification
    # ------------------------------------------------------------------

    def _classify_rows(
        self, df: pl.DataFrame, result: ValueCleanResult
    ) -> tuple[pl.DataFrame, ValueCleanResult]:
        """Add ``row_type`` column based on bank_name and serial_no content."""
        row_types: list[str] = []

        has_bank_name  = "bank_name"  in df.columns
        has_serial_no  = "serial_no"  in df.columns

        bank_names = df["bank_name"].to_list()  if has_bank_name  else [None] * len(df)
        serial_nos = df["serial_no"].to_list()  if has_serial_no  else [None] * len(df)

        for bank_name, serial_no in zip(bank_names, serial_nos):
            rt = self._classify_row(bank_name, serial_no)
            row_types.append(rt)

        # Insert row_type right after source_schema
        rt_series = pl.Series("row_type", row_types, dtype=pl.String)
        insert_after = "source_schema"
        if insert_after in df.columns:
            idx = df.columns.index(insert_after) + 1
            cols_before = df.columns[:idx]
            cols_after  = df.columns[idx:]
            df = pl.concat(
                [df.select(cols_before),
                 rt_series.to_frame(),
                 df.select(cols_after)],
                how="horizontal",
            )
        else:
            df = df.with_columns(rt_series)

        counts: dict[str, int] = {}
        for rt in row_types:
            counts[rt] = counts.get(rt, 0) + 1
        result.row_type_counts = counts

        return df, result

    @staticmethod
    def _classify_row(bank_name: str | None, serial_no: str | None) -> str:
        """Classify a single row. Pure function — no side effects."""
        bn = (bank_name or "").strip()
        sn = (serial_no or "").strip()
        bn_lo = bn.lower()
        sn_lo = sn.lower()

        # Empty row
        if not bn and not sn:
            return "empty"

        # Total rows — bank_name == "Total" (Schema_B/C) or serial_no == "Total" (Schema_A)
        if bn_lo == "total" or sn_lo in _TOTAL_SERIAL_VALUES:
            return "total"

        # Section header
        # Schema_B/C: name in bank_name; Schema_A: name in serial_no (bank_name is null)
        if bn_lo in _SECTION_HEADER_NAMES or sn_lo in _SECTION_HEADER_NAMES:
            return "section_header"

        # Footnote detected in bank_name (Schema_B/C format)
        if bn and any(bn_lo.startswith(p) for p in _FOOTNOTE_BANK_PREFIXES):
            return "footnote"

        # Footnote detected in serial_no (Schema_A format: long text in sn col)
        if sn and any(sn_lo.startswith(p) for p in _FOOTNOTE_SERIAL_PREFIXES):
            return "footnote"

        # Footnote: serial_no contains a digit followed by a long text description
        if sn and re.match(r"^\d+\s+[A-Za-z]{4}", sn):
            return "footnote"

        # Provisional note
        if "provisional" in sn_lo or "provisional" in bn_lo:
            return "footnote"

        return "bank"
