"""
canonical_schema.py
===================
Defines the ONE canonical schema that every RBI ATM/POS/Card workbook maps into.

All column definitions are frozen dataclasses so nothing can be mutated at
runtime.  The ordered tuple ``CANONICAL_COLUMNS`` is the single source of truth
for column names, order, and nullability.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import polars as pl

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CanonicalColumn:
    name: str
    description: str
    nullable: bool = True
    unit: str | None = None   # "Rs000" | "lakh" | None


# ---------------------------------------------------------------------------
# Ordered canonical column definitions
# ---------------------------------------------------------------------------
# Sections:
#   1. Metadata       — added by the transformer, not from the Excel file
#   2. Identifiers    — bank serial number and name
#   3. Infrastructure — outstanding counts at end of month
#   4. Credit Card transactions (Schema_A: value in Rs'000 | Schema_B/C: value in Lakh)
#   5. Debit Card transactions (same split)
# ---------------------------------------------------------------------------

CANONICAL_COLUMNS: tuple[CanonicalColumn, ...] = (
    # 1. Metadata
    CanonicalColumn(
        "manifest_key",  "Workbook identifier e.g. Jan2022",         nullable=False),
    CanonicalColumn(
        "year",          "Calendar year (integer)",                   nullable=False),
    CanonicalColumn(
        "month",         "Calendar month 1-12 (integer)",             nullable=False),
    CanonicalColumn(
        "source_schema", "Detected inspection schema ID",             nullable=False),

    # 2. Identifiers
    CanonicalColumn(
        "serial_no",     "Bank serial number (Schema_A only)"),
    CanonicalColumn(
        "bank_name",     "Bank name as printed in the workbook",      nullable=False),

    # 3. Infrastructure — outstanding counts
    CanonicalColumn(
        "atm_crm_onsite",
        "On-site ATM/CRM count (outstanding, end of month)"),
    CanonicalColumn(
        "atm_crm_offsite",
        "Off-site ATM/CRM count (outstanding, end of month)"),
    CanonicalColumn(
        "pos_count",
        "Total PoS terminal count (Schema_A only; single merged column)"),
    CanonicalColumn(
        "pos_online",
        "Online/On-line PoS terminal count (Schema_B/C only)"),
    CanonicalColumn(
        "pos_offline",
        "Offline/Off-line PoS terminal count (Schema_B/C only)"),
    CanonicalColumn(
        "micro_atm",
        "Micro ATM count (outstanding, end of month)"),
    CanonicalColumn(
        "bharat_qr",
        "Bharat QR / Bharat QR Code count"),
    CanonicalColumn(
        "upi_qr",
        "UPI QR Code count (Schema_A only)"),
    CanonicalColumn(
        "credit_cards_outstanding",
        "Outstanding Credit Cards (end of month)"),
    CanonicalColumn(
        "debit_cards_outstanding",
        "Outstanding Debit Cards (end of month)"),

    # 4. Credit Card transactions — Schema_A structure (values in Rs'000)
    CanonicalColumn(
        "cc_pos_txn_vol",
        "CC: Card payments at PoS — transaction volume (actuals)"),
    CanonicalColumn(
        "cc_pos_txn_val_rs000",
        "CC: Card payments at PoS — transaction value (Rs'000)", unit="Rs000"),
    CanonicalColumn(
        "cc_pos_txn_val_lakh",
        "CC: PoS transactions — value in Rupees Lakh (Schema_B/C only)", unit="lakh"),
    CanonicalColumn(
        "cc_online_txn_vol",
        "CC: Online (e-com) — transaction volume (Schema_A only)"),
    CanonicalColumn(
        "cc_online_txn_val_rs000",
        "CC: Online (e-com) — transaction value (Rs'000)", unit="Rs000"),
    CanonicalColumn(
        "cc_other_txn_vol",
        "CC: Other transactions — volume (Schema_A only)"),
    CanonicalColumn(
        "cc_other_txn_val_rs000",
        "CC: Other transactions — value (Rs'000)", unit="Rs000"),
    CanonicalColumn(
        "cc_atm_withdraw_vol",
        "CC: Cash withdrawal at ATM — volume (Schema_A only)"),
    CanonicalColumn(
        "cc_atm_withdraw_val_rs000",
        "CC: Cash withdrawal at ATM — value (Rs'000)", unit="Rs000"),

    # 4b. Credit Card transactions — Schema_B/C structure (values in Rupees Lakh)
    CanonicalColumn(
        "cc_atm_txn_vol",
        "CC: ATM transactions — volume (Schema_B/C only)"),
    CanonicalColumn(
        "cc_atm_txn_val_lakh",
        "CC: ATM transactions — value in Rupees Lakh (Schema_B/C only)", unit="lakh"),

    # 5. Debit Card transactions — Schema_A structure
    CanonicalColumn(
        "dc_pos_txn_vol",
        "DC: Card payments at PoS — transaction volume (actuals)"),
    CanonicalColumn(
        "dc_pos_txn_val_rs000",
        "DC: Card payments at PoS — transaction value (Rs'000)", unit="Rs000"),
    CanonicalColumn(
        "dc_pos_txn_val_lakh",
        "DC: PoS transactions — value in Rupees Lakh (Schema_B/C only)", unit="lakh"),
    CanonicalColumn(
        "dc_online_txn_vol",
        "DC: Online (e-com) — transaction volume (Schema_A only)"),
    CanonicalColumn(
        "dc_online_txn_val_rs000",
        "DC: Online (e-com) — transaction value (Rs'000)", unit="Rs000"),
    CanonicalColumn(
        "dc_other_txn_vol",
        "DC: Other transactions — volume (Schema_A only)"),
    CanonicalColumn(
        "dc_other_txn_val_rs000",
        "DC: Other transactions — value (Rs'000)", unit="Rs000"),
    CanonicalColumn(
        "dc_atm_withdraw_vol",
        "DC: Cash withdrawal at ATM — volume (Schema_A only)"),
    CanonicalColumn(
        "dc_atm_withdraw_val_rs000",
        "DC: Cash withdrawal at ATM — value (Rs'000)", unit="Rs000"),
    CanonicalColumn(
        "dc_pos_withdraw_vol",
        "DC: Cash withdrawal at PoS — volume (Schema_A only)"),
    CanonicalColumn(
        "dc_pos_withdraw_val_rs000",
        "DC: Cash withdrawal at PoS — value (Rs'000)", unit="Rs000"),

    # 5b. Debit Card transactions — Schema_B/C structure
    CanonicalColumn(
        "dc_atm_txn_vol",
        "DC: ATM transactions — volume (Schema_B/C only)"),
    CanonicalColumn(
        "dc_atm_txn_val_lakh",
        "DC: ATM transactions — value in Rupees Lakh (Schema_B/C only)", unit="lakh"),
)

# Derived constants used throughout the package
CANONICAL_COLUMN_NAMES: tuple[str, ...] = tuple(c.name for c in CANONICAL_COLUMNS)
_CANONICAL_SET: frozenset[str] = frozenset(CANONICAL_COLUMN_NAMES)

METADATA_COLUMNS: frozenset[str] = frozenset(
    {"manifest_key", "year", "month", "source_schema"}
)


# ---------------------------------------------------------------------------
# CanonicalSchema — validation helper
# ---------------------------------------------------------------------------


class CanonicalSchema:
    """
    Validates that a polars DataFrame conforms to the canonical schema.

    Check:
    - Exact set of column names
    - Exact ordering
    """

    def __init__(self) -> None:
        self.columns: tuple[CanonicalColumn, ...] = CANONICAL_COLUMNS
        self.column_names: tuple[str, ...] = CANONICAL_COLUMN_NAMES

    def validate(self, df: "pl.DataFrame", label: str = "") -> list[str]:
        """
        Return violation messages.  Empty list = DataFrame is conformant.
        Raises nothing — errors are returned for the caller to handle.
        """
        errors: list[str] = []
        actual   = list(df.columns)
        expected = list(self.column_names)

        if actual == expected:
            return []

        missing = [c for c in expected if c not in actual]
        extra   = [c for c in actual   if c not in expected]
        prefix  = f"[{label}] " if label else ""

        if missing:
            errors.append(f"{prefix}Missing canonical columns: {missing}")
        if extra:
            errors.append(f"{prefix}Extra columns not in canonical schema: {extra}")
        if not missing and not extra:
            # Same set, wrong order
            errors.append(
                f"{prefix}Columns present but in wrong order. "
                f"First divergence at index "
                f"{next(i for i,(a,e) in enumerate(zip(actual,expected)) if a!=e)}"
            )

        return errors
