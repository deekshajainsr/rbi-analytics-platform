"""
validators.py
=============
Step 6 of the cleaning pipeline: validate cleaned DataFrames and surface
data-quality warnings.

Checks performed (on bank rows only unless noted)
-------------------------------------------------
1. Negative infrastructure counts (ATM/PoS/card counts).
2. Duplicate bank names within the same workbook.
3. Bank rows with a null bank_name.
4. Null year or month values (all rows).

No rows are dropped; warnings are accumulated in ``ValidationResult``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import polars as pl

logger = logging.getLogger(__name__)

# Infrastructure count columns that must be non-negative for bank rows
_INFRA_COUNT_COLS: tuple[str, ...] = (
    "atm_crm_onsite", "atm_crm_offsite",
    "pos_count", "pos_online", "pos_offline",
    "micro_atm", "bharat_qr", "upi_qr",
    "credit_cards_outstanding", "debit_cards_outstanding",
)


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class ValidationResult:
    """Warnings raised during the validation pass for one workbook."""

    warnings: list[str] = field(default_factory=list)

    @property
    def warning_count(self) -> int:
        return len(self.warnings)


# ---------------------------------------------------------------------------
# DataValidator
# ---------------------------------------------------------------------------

class DataValidator:
    """
    Validates a cleaned DataFrame and returns a ``ValidationResult`` with any
    data-quality warnings.

    Does not raise exceptions — every issue is recorded as a warning string.
    """

    def validate(
        self, df: pl.DataFrame, label: str = ""
    ) -> ValidationResult:
        """
        Run all validation checks and return accumulated warnings.
        """
        result = ValidationResult()

        has_row_type = "row_type" in df.columns
        bank_df = (
            df.filter(pl.col("row_type") == "bank")
            if has_row_type
            else df
        )

        self._check_negative_counts(bank_df, result)
        self._check_duplicate_bank_names(bank_df, result)
        self._check_missing_bank_name(bank_df, result)
        self._check_missing_year_month(df, result)

        if result.warnings:
            logger.warning(
                "%s: %d validation warning(s)", label, result.warning_count
            )
            for w in result.warnings:
                logger.warning("  %s: %s", label, w)
        else:
            logger.debug("%s: validation passed", label)

        return result

    # ------------------------------------------------------------------
    # Individual checks
    # ------------------------------------------------------------------

    @staticmethod
    def _check_negative_counts(
        bank_df: pl.DataFrame, result: ValidationResult
    ) -> None:
        for col in _INFRA_COUNT_COLS:
            if col not in bank_df.columns:
                continue
            series = bank_df[col]
            if series.dtype not in (pl.Int64, pl.Int32, pl.Int16, pl.Int8):
                continue
            n_neg = int((series < 0).sum())
            if n_neg > 0:
                result.warnings.append(
                    f"{col}: {n_neg} negative value(s) in bank rows"
                )

    @staticmethod
    def _check_duplicate_bank_names(
        bank_df: pl.DataFrame, result: ValidationResult
    ) -> None:
        if "bank_name" not in bank_df.columns:
            return
        names = bank_df["bank_name"].drop_nulls()
        if names.is_duplicated().any():
            dupes = (
                names.filter(names.is_duplicated()).unique().sort().to_list()
            )
            result.warnings.append(
                f"Duplicate bank name(s) in bank rows: {dupes}"
            )

    @staticmethod
    def _check_missing_bank_name(
        bank_df: pl.DataFrame, result: ValidationResult
    ) -> None:
        if "bank_name" not in bank_df.columns:
            return
        n_null = int(bank_df["bank_name"].is_null().sum())
        if n_null > 0:
            result.warnings.append(
                f"{n_null} bank row(s) have a null bank_name"
            )

    @staticmethod
    def _check_missing_year_month(
        df: pl.DataFrame, result: ValidationResult
    ) -> None:
        for col in ("year", "month"):
            if col not in df.columns:
                continue
            n_null = int(df[col].is_null().sum())
            if n_null > 0:
                result.warnings.append(
                    f"{n_null} row(s) have a null {col}"
                )
