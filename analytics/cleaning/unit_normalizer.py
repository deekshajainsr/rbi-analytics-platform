"""
unit_normalizer.py
==================
Step 4 of the cleaning pipeline: normalise all transaction values to a single
canonical unit — **Rupees Lakh**.

Schema context
--------------
The canonical schema carries two unit variants for the same transactions:

  * ``*_val_rs000`` — Schema_A workbooks (value in Rs'000).
    cc/dc_pos_txn_val_rs000 share a parallel ``*_val_lakh`` column which
    Schema_B/C populates; the remaining seven ``*_rs000`` columns are
    Schema_A-only with no lakh counterpart.

  * ``*_val_lakh``  — Schema_B/C workbooks.

After normalisation every value column exists only in Lakh so that downstream
analysis can treat all 53 workbooks identically.

Steps
-----
1. Load conversion rules from ``config/units.yaml``.
2. For ``fill_existing_lakh`` pairs: fill the existing lakh column from the
   rs000 column × factor (for rows where the lakh column is null).
   Converted values with |value| < EPSILON are clamped to exactly 0.0.
3. For ``create_new_lakh`` pairs: add a new lakh column (rs000 × factor).
   Converted values with |value| < EPSILON are clamped to exactly 0.0.
4. Drop all nine ``*_rs000`` columns.
5. Reorder columns to ``CLEANED_COLUMN_NAMES``.

Epsilon clamping
----------------
Multiplying Rs'000 values by 0.01 can introduce sub-nanolakh float64
artifacts (e.g. -3e-7) on near-zero source values.  After each conversion
any result whose absolute magnitude is below ``EPSILON`` is set to 0.0.
``EPSILON`` defaults to 1e-6 and can be overridden in ``units.yaml`` via the
``epsilon`` key.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl
import yaml

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Epsilon clamping threshold (configurable via units.yaml ``epsilon`` key)
# ---------------------------------------------------------------------------

EPSILON: float = 1e-6  # converted lakh values with |value| < EPSILON → 0.0


def _clamp_expr(expr: pl.Expr, epsilon: float = EPSILON) -> pl.Expr:
    """
    Return a Polars expression that sets values with |value| < *epsilon* to 0.0.

    Only values produced by unit conversion should be passed through this
    function — pre-existing values are never modified.
    """
    return (
        pl.when(expr.abs() < epsilon)
        .then(pl.lit(0.0, dtype=pl.Float64))
        .otherwise(expr)
    )


# ---------------------------------------------------------------------------
# Cleaned-schema column order (output of this module = final cleaned schema)
# ---------------------------------------------------------------------------

CLEANED_COLUMN_NAMES: tuple[str, ...] = (
    # Metadata
    "manifest_key",
    "year",
    "month",
    "source_schema",
    "row_type",
    # Identifiers
    "serial_no",
    "bank_name",
    # Infrastructure counts (outstanding, end of month)
    "atm_crm_onsite",
    "atm_crm_offsite",
    "pos_count",
    "pos_online",
    "pos_offline",
    "micro_atm",
    "bharat_qr",
    "upi_qr",
    "credit_cards_outstanding",
    "debit_cards_outstanding",
    # Credit Card transactions — all values in Rupees Lakh
    "cc_pos_txn_vol",
    "cc_pos_txn_val_lakh",
    "cc_online_txn_vol",
    "cc_online_txn_val_lakh",
    "cc_other_txn_vol",
    "cc_other_txn_val_lakh",
    "cc_atm_withdraw_vol",
    "cc_atm_withdraw_val_lakh",
    "cc_atm_txn_vol",
    "cc_atm_txn_val_lakh",
    # Debit Card transactions — all values in Rupees Lakh
    "dc_pos_txn_vol",
    "dc_pos_txn_val_lakh",
    "dc_online_txn_vol",
    "dc_online_txn_val_lakh",
    "dc_other_txn_vol",
    "dc_other_txn_val_lakh",
    "dc_atm_withdraw_vol",
    "dc_atm_withdraw_val_lakh",
    "dc_pos_withdraw_vol",
    "dc_pos_withdraw_val_lakh",
    "dc_atm_txn_vol",
    "dc_atm_txn_val_lakh",
)


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class NormalizationResult:
    """Statistics from the UnitNormalizer pass."""

    factor: float = 0.0
    epsilon: float = EPSILON
    filled_lakh_cols: list[str] = field(default_factory=list)
    created_lakh_cols: list[str] = field(default_factory=list)
    dropped_rs000_cols: list[str] = field(default_factory=list)
    rows_filled: int = 0        # rows where a fill_existing conversion happened
    clamped_cols: list[str] = field(default_factory=list)  # cols where epsilon clamp applied


# ---------------------------------------------------------------------------
# UnitNormalizer
# ---------------------------------------------------------------------------

class UnitNormalizer:
    """
    Converts Rs'000 columns to Lakh and restructures the DataFrame to the
    39-column cleaned schema defined by ``CLEANED_COLUMN_NAMES``.

    Parameters
    ----------
    units_yaml:
        Path to ``config/units.yaml``.
    """

    def __init__(self, units_yaml: Path) -> None:
        with units_yaml.open(encoding="utf-8") as fh:
            cfg = yaml.safe_load(fh)

        self._factor: float   = float(cfg["rs000_to_lakh_factor"])
        self._epsilon: float  = float(cfg.get("epsilon", EPSILON))
        self._fill_existing: dict[str, str] = dict(cfg.get("fill_existing_lakh", {}))
        self._create_new: dict[str, str]    = dict(cfg.get("create_new_lakh", {}))
        self._all_rs000: list[str] = (
            list(self._fill_existing.keys()) + list(self._create_new.keys())
        )

    def normalize(
        self, df: pl.DataFrame, label: str = ""
    ) -> tuple[pl.DataFrame, NormalizationResult]:
        """
        Apply unit normalization and return ``(cleaned_df, result_stats)``.
        """
        result = NormalizationResult(factor=self._factor, epsilon=self._epsilon)

        # ── Step 1: Fill existing lakh columns from rs000 × factor ────────
        # Epsilon clamp applied only to the converted value (inner .then branch)
        # so pre-existing Schema_B/C values in these columns are never touched.
        fill_exprs: list[pl.Expr] = []
        for rs000_col, lakh_col in self._fill_existing.items():
            if rs000_col not in df.columns or lakh_col not in df.columns:
                logger.warning(
                    "%s: fill_existing pair (%s -> %s) missing from DataFrame",
                    label, rs000_col, lakh_col,
                )
                continue
            converted = pl.col(rs000_col) * self._factor
            filled = (
                pl.when(pl.col(lakh_col).is_null() & pl.col(rs000_col).is_not_null())
                .then(_clamp_expr(converted, self._epsilon))
                .otherwise(pl.col(lakh_col))
                .alias(lakh_col)
            )
            fill_exprs.append(filled)
            result.filled_lakh_cols.append(lakh_col)
            result.clamped_cols.append(lakh_col)

        if fill_exprs:
            # Count rows where fill actually triggered (before applying)
            fill_mask = pl.lit(False)
            for rs000_col, lakh_col in self._fill_existing.items():
                if rs000_col in df.columns and lakh_col in df.columns:
                    fill_mask = fill_mask | (
                        pl.col(lakh_col).is_null() & pl.col(rs000_col).is_not_null()
                    )
            result.rows_filled = int(df.select(fill_mask.sum()).item())
            df = df.with_columns(fill_exprs)

        # ── Step 2: Create new lakh columns from rs000 × factor ───────────
        # These columns are entirely new — every non-null value comes from
        # conversion, so the epsilon clamp is applied unconditionally.
        new_exprs: list[pl.Expr] = []
        for rs000_col, lakh_col in self._create_new.items():
            if rs000_col not in df.columns:
                logger.warning(
                    "%s: create_new source column %s missing from DataFrame",
                    label, rs000_col,
                )
                continue
            converted = pl.col(rs000_col) * self._factor
            new_exprs.append(_clamp_expr(converted, self._epsilon).alias(lakh_col))
            result.created_lakh_cols.append(lakh_col)
            result.clamped_cols.append(lakh_col)

        if new_exprs:
            df = df.with_columns(new_exprs)

        # ── Step 3: Drop all rs000 columns ────────────────────────────────
        to_drop = [c for c in self._all_rs000 if c in df.columns]
        if to_drop:
            df = df.drop(to_drop)
        result.dropped_rs000_cols = to_drop

        # ── Step 4: Reorder to cleaned schema ─────────────────────────────
        available = set(df.columns)
        ordered = [c for c in CLEANED_COLUMN_NAMES if c in available]
        df = df.select(ordered)

        logger.debug(
            "%s: factor=%.4f  epsilon=%.2e  filled=%s  created=%s  dropped=%s  rows_filled=%d",
            label, self._factor, self._epsilon,
            result.filled_lakh_cols, result.created_lakh_cols,
            result.dropped_rs000_cols, result.rows_filled,
        )
        return df, result
