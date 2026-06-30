"""
datatype_converter.py
=====================
Step 3 of the cleaning pipeline: convert all numeric-string columns to proper
polars numeric types.

Rules
-----
- Commas are stripped from numeric strings (Indian lakh/crore grouping).
- Parenthesised negatives  ``(123)``  are rewritten as  ``-123``.
- year  → Int16     month → Int8     serial_no → Int16 (null on non-numeric)
- Count / volume columns  → Int64    (null on parse failure)
- Value columns           → Float64  (null on parse failure)
- String metadata columns remain pl.String.

No rows are dropped; invalid parses become null and are counted in the result.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import polars as pl

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Column → target dtype mapping
# ---------------------------------------------------------------------------

_INT16_COLS: frozenset[str] = frozenset({"year", "month"})

_NULLABLE_INT16_COLS: frozenset[str] = frozenset({"serial_no"})

_INT64_COLS: frozenset[str] = frozenset({
    # Infrastructure counts
    "atm_crm_onsite", "atm_crm_offsite",
    "pos_count", "pos_online", "pos_offline",
    "micro_atm", "bharat_qr", "upi_qr",
    "credit_cards_outstanding", "debit_cards_outstanding",
    # Transaction volumes
    "cc_pos_txn_vol", "cc_online_txn_vol", "cc_other_txn_vol",
    "cc_atm_withdraw_vol", "cc_atm_txn_vol",
    "dc_pos_txn_vol", "dc_online_txn_vol", "dc_other_txn_vol",
    "dc_atm_withdraw_vol", "dc_pos_withdraw_vol", "dc_atm_txn_vol",
})

_FLOAT64_COLS: frozenset[str] = frozenset({
    # Values in Rs'000 (Schema_A) — will be converted to Lakh by UnitNormalizer
    "cc_pos_txn_val_rs000",
    "cc_online_txn_val_rs000",
    "cc_other_txn_val_rs000",
    "cc_atm_withdraw_val_rs000",
    "dc_pos_txn_val_rs000",
    "dc_online_txn_val_rs000",
    "dc_other_txn_val_rs000",
    "dc_atm_withdraw_val_rs000",
    "dc_pos_withdraw_val_rs000",
    # Values in Lakh (Schema_B/C)
    "cc_pos_txn_val_lakh",
    "cc_atm_txn_val_lakh",
    "dc_pos_txn_val_lakh",
    "dc_atm_txn_val_lakh",
})

# Columns that stay as pl.String after conversion
_STRING_COLS: frozenset[str] = frozenset({
    "manifest_key", "source_schema", "bank_name", "row_type",
})

# Regex that matches a parenthesised non-negative number (accounting negatives)
_PAREN_PATTERN: str = r"^\((\d+(?:\.\d+)?)\)$"


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class ConversionResult:
    """Statistics from the DatatypeConverter pass."""

    converted_columns: int = 0
    conversion_nulls: int = 0         # total cells that became null due to parse failure
    column_nulls: dict[str, int] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# DatatypeConverter
# ---------------------------------------------------------------------------

class DatatypeConverter:
    """
    Converts String columns produced by ValueCleaner into typed polars columns.

    Numeric cleaning steps (applied per column before casting):
      1. Remove commas  (Indian grouping: ``"1,23,456"`` → ``"123456"``)
      2. Rewrite parenthesised negatives  (``"(123)"`` → ``"-123"``)
      3. Cast to target dtype with ``strict=False`` — unparseable → null
    """

    def convert(
        self, df: pl.DataFrame, label: str = ""
    ) -> tuple[pl.DataFrame, ConversionResult]:
        """
        Apply type conversion to all known numeric columns.

        Returns ``(converted_df, result_stats)``.
        """
        result = ConversionResult()
        exprs: list[pl.Expr] = []

        for col in df.columns:
            dtype = df[col].dtype
            if col in _STRING_COLS or dtype != pl.String:
                exprs.append(pl.col(col))
                continue

            target = self._target_dtype(col)
            if target is None:
                # Unknown column — leave as String
                exprs.append(pl.col(col))
                continue

            cleaned = self._clean_numeric_string(col)
            exprs.append(cleaned.cast(target, strict=False).alias(col))
            result.converted_columns += 1

        df_new = df.select(exprs)

        # Count parse-failure nulls (new nulls introduced by casting)
        for col in df.columns:
            if df[col].dtype == pl.String and col not in _STRING_COLS:
                if self._target_dtype(col) is not None:
                    before = df[col].null_count()
                    after  = df_new[col].null_count()
                    delta  = after - before
                    if delta > 0:
                        result.conversion_nulls += delta
                        result.column_nulls[col] = delta

        logger.debug(
            "%s: converted %d columns, %d parse-failure nulls",
            label, result.converted_columns, result.conversion_nulls,
        )
        return df_new, result

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _target_dtype(col: str) -> type | None:
        """Return the target polars dtype for *col*, or None if unknown."""
        if col in _INT16_COLS:
            return pl.Int16
        if col in _NULLABLE_INT16_COLS:
            return pl.Int16
        if col in _INT64_COLS:
            return pl.Int64
        if col in _FLOAT64_COLS:
            return pl.Float64
        return None

    @staticmethod
    def _clean_numeric_string(col: str) -> pl.Expr:
        """
        Return a polars Expr that:
          1. Strips commas
          2. Converts ``(N)`` → ``-N``
        ready to be cast to numeric.
        """
        no_commas = pl.col(col).str.replace_all(",", "")
        # Replace (digits) with -digits using regex capture group
        return no_commas.str.replace(_PAREN_PATTERN, "-$1")
