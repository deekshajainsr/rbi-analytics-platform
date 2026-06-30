"""
schema_mapper.py
================
Domain knowledge: maps every column position in each schema variant to a
canonical column name.

The mapping is defined as Python constants (``_SCHEMA_*_POSITION_MAP``) and
can be serialised to / loaded from ``config/schema_mapping.yaml``.

The YAML file becomes the editable source of truth after the first run:
analysts can override individual ``canonical`` values without touching Python.

Column-position semantics (0-indexed, from openpyxl max_column count)
----------------------------------------------------------------------
Schema_A (31 cols, Mar 2022 - present):
  pos 0  = empty / "Note" column  (skipped)
  pos 1  = Sr. No.
  pos 2  = Bank Name
  pos 3  = Infrastructure > ATMs & CRMs > On-site
  pos 4  = Infrastructure > ATMs & CRMs > Off-site
  pos 5  = Infrastructure > PoS (total)
  pos 6  = Infrastructure > Micro ATMs
  pos 7  = Infrastructure > Bharat QR Codes
  pos 8  = Infrastructure > UPI QR Codes
  pos 9  = Infrastructure > Credit Cards (outstanding)
  pos 10 = Infrastructure > Debit Cards  (outstanding)
  pos 11 = CC > Card Payments at PoS > Volume
  pos 12 = CC > Card Payments at PoS > Value (Rs'000)
  pos 13 = CC > Online (e-com) > Volume
  pos 14 = CC > Online (e-com) > Value (Rs'000)
  pos 15 = CC > Others > Volume
  pos 16 = CC > Others > Value (Rs'000)
  pos 17 = CC > Cash Withdrawal at ATM > Volume
  pos 18 = CC > Cash Withdrawal at ATM > Value (Rs'000)
  pos 19 = DC > Card Payments at PoS > Volume
  pos 20 = DC > Card Payments at PoS > Value (Rs'000)
  pos 21 = DC > Online (e-com) > Volume
  pos 22 = DC > Online (e-com) > Value (Rs'000)
  pos 23 = DC > Others > Volume
  pos 24 = DC > Others > Value (Rs'000)
  pos 25 = DC > Cash Withdrawal at ATM > Volume
  pos 26 = DC > Cash Withdrawal at ATM > Value (Rs'000)
  pos 27 = DC > Cash Withdrawal at PoS > Volume
  pos 28 = DC > Cash Withdrawal at PoS > Value (Rs'000)
  pos 29 = empty  (skipped)
  pos 30 = empty  (skipped)

Schema_B (18 cols, Jan 2022):
  pos 0  = empty row-label column  (skipped)
  pos 1  = Bank Name
  pos 2  = ATMs > On-site
  pos 3  = ATMs > Off-site
  pos 4  = PoS > On-line
  pos 5  = PoS > Off-line
  pos 6  = Micro ATMs
  pos 7  = Bharat QR
  pos 8  = Credit Cards > Outstanding (end of month)
  pos 9  = Credit Cards > ATM Transactions > Volume
  pos 10 = Credit Cards > PoS Transactions > Volume
  pos 11 = Credit Cards > ATM Transactions > Value (Rupees Lakh)
  pos 12 = Credit Cards > PoS Transactions > Value (Rupees Lakh)
  pos 13 = Debit Cards > Outstanding (end of month)
  pos 14 = Debit Cards > ATM Transactions > Volume
  pos 15 = Debit Cards > PoS Transactions > Volume
  pos 16 = Debit Cards > ATM Transactions > Value (Rupees Lakh)
  pos 17 = Debit Cards > PoS Transactions > Value (Rupees Lakh)

Schema_C (18 cols, Feb 2022): identical to Schema_B except col header
  pos 2 = "ATMs & CRMs > On-site"  (instead of "ATMs > On-site")
  pos 3 = "ATMs & CRMs > Off-site" (instead of "ATMs > Off-site")
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from analytics.standardization.canonical_schema import (
    CANONICAL_COLUMN_NAMES,
    METADATA_COLUMNS,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Per-schema position maps  (domain knowledge — update here if RBI changes format)
# ---------------------------------------------------------------------------

_SCHEMA_A_POSITION_MAP: dict[int, str] = {
    1:  "serial_no",
    2:  "bank_name",
    3:  "atm_crm_onsite",
    4:  "atm_crm_offsite",
    5:  "pos_count",
    6:  "micro_atm",
    7:  "bharat_qr",
    8:  "upi_qr",
    9:  "credit_cards_outstanding",
    10: "debit_cards_outstanding",
    11: "cc_pos_txn_vol",
    12: "cc_pos_txn_val_rs000",
    13: "cc_online_txn_vol",
    14: "cc_online_txn_val_rs000",
    15: "cc_other_txn_vol",
    16: "cc_other_txn_val_rs000",
    17: "cc_atm_withdraw_vol",
    18: "cc_atm_withdraw_val_rs000",
    19: "dc_pos_txn_vol",
    20: "dc_pos_txn_val_rs000",
    21: "dc_online_txn_vol",
    22: "dc_online_txn_val_rs000",
    23: "dc_other_txn_vol",
    24: "dc_other_txn_val_rs000",
    25: "dc_atm_withdraw_vol",
    26: "dc_atm_withdraw_val_rs000",
    27: "dc_pos_withdraw_vol",
    28: "dc_pos_withdraw_val_rs000",
}

_SCHEMA_A_SOURCE_LABELS: dict[int, str] = {
    1:  "Sr. No.",
    2:  "Bank Name",
    3:  "Infrastructure > ATMs & CRMs > On-site",
    4:  "Infrastructure > ATMs & CRMs > Off-site",
    5:  "Infrastructure > PoS",
    6:  "Infrastructure > Micro ATMs",
    7:  "Infrastructure > Bharat QR Codes",
    8:  "Infrastructure > UPI QR Codes",
    9:  "Infrastructure > Credit Cards (outstanding)",
    10: "Infrastructure > Debit Cards (outstanding)",
    11: "Credit Card > Card Payments at PoS > Volume",
    12: "Credit Card > Card Payments at PoS > Value (Rs'000)",
    13: "Credit Card > Online (e-com) > Volume",
    14: "Credit Card > Online (e-com) > Value (Rs'000)",
    15: "Credit Card > Others > Volume",
    16: "Credit Card > Others > Value (Rs'000)",
    17: "Credit Card > Cash Withdrawal at ATM > Volume",
    18: "Credit Card > Cash Withdrawal at ATM > Value (Rs'000)",
    19: "Debit Card > Card Payments at PoS > Volume",
    20: "Debit Card > Card Payments at PoS > Value (Rs'000)",
    21: "Debit Card > Online (e-com) > Volume",
    22: "Debit Card > Online (e-com) > Value (Rs'000)",
    23: "Debit Card > Others > Volume",
    24: "Debit Card > Others > Value (Rs'000)",
    25: "Debit Card > Cash Withdrawal at ATM > Volume",
    26: "Debit Card > Cash Withdrawal at ATM > Value (Rs'000)",
    27: "Debit Card > Cash Withdrawal at PoS > Volume",
    28: "Debit Card > Cash Withdrawal at PoS > Value (Rs'000)",
}

_SCHEMA_A_SKIP_POSITIONS: list[int] = [0, 29, 30]


_SCHEMA_B_POSITION_MAP: dict[int, str] = {
    1:  "bank_name",
    2:  "atm_crm_onsite",
    3:  "atm_crm_offsite",
    4:  "pos_online",
    5:  "pos_offline",
    6:  "micro_atm",
    7:  "bharat_qr",
    8:  "credit_cards_outstanding",
    9:  "cc_atm_txn_vol",
    10: "cc_pos_txn_vol",
    11: "cc_atm_txn_val_lakh",
    12: "cc_pos_txn_val_lakh",
    13: "debit_cards_outstanding",
    14: "dc_atm_txn_vol",
    15: "dc_pos_txn_vol",
    16: "dc_atm_txn_val_lakh",
    17: "dc_pos_txn_val_lakh",
}

_SCHEMA_B_SOURCE_LABELS: dict[int, str] = {
    1:  "Bank Name",
    2:  "ATMs > On-site",
    3:  "ATMs > Off-site",
    4:  "PoS > On-line",
    5:  "PoS > Off-line",
    6:  "Micro ATMs",
    7:  "Bharat QR",
    8:  "Credit Cards > Outstanding (end of month)",
    9:  "Credit Cards > ATM Transactions > Volume",
    10: "Credit Cards > PoS Transactions > Volume",
    11: "Credit Cards > ATM Transactions > Value (Rupees Lakh)",
    12: "Credit Cards > PoS Transactions > Value (Rupees Lakh)",
    13: "Debit Cards > Outstanding (end of month)",
    14: "Debit Cards > ATM Transactions > Volume",
    15: "Debit Cards > PoS Transactions > Volume",
    16: "Debit Cards > ATM Transactions > Value (Rupees Lakh)",
    17: "Debit Cards > PoS Transactions > Value (Rupees Lakh)",
}

_SCHEMA_B_SKIP_POSITIONS: list[int] = [0]


# Schema_C is structurally identical to Schema_B;
# only the source label for cols 2-3 differs (ATMs vs ATMs & CRMs).
_SCHEMA_C_POSITION_MAP: dict[int, str] = {**_SCHEMA_B_POSITION_MAP}
_SCHEMA_C_SOURCE_LABELS: dict[int, str] = {
    **_SCHEMA_B_SOURCE_LABELS,
    2: "ATMs & CRMs > On-site",
    3: "ATMs & CRMs > Off-site",
}
_SCHEMA_C_SKIP_POSITIONS: list[int] = [0]


# ---------------------------------------------------------------------------
# Registry — add new schema variants here
# ---------------------------------------------------------------------------

_POSITION_MAPS: dict[str, dict[int, str]] = {
    "Schema_A": _SCHEMA_A_POSITION_MAP,
    "Schema_B": _SCHEMA_B_POSITION_MAP,
    "Schema_C": _SCHEMA_C_POSITION_MAP,
}

_SOURCE_LABELS: dict[str, dict[int, str]] = {
    "Schema_A": _SCHEMA_A_SOURCE_LABELS,
    "Schema_B": _SCHEMA_B_SOURCE_LABELS,
    "Schema_C": _SCHEMA_C_SOURCE_LABELS,
}

_SKIP_POSITIONS: dict[str, list[int]] = {
    "Schema_A": _SCHEMA_A_SKIP_POSITIONS,
    "Schema_B": _SCHEMA_B_SKIP_POSITIONS,
    "Schema_C": _SCHEMA_C_SKIP_POSITIONS,
}

_DESCRIPTIONS: dict[str, str] = {
    "Schema_A": "Standard 31-column format (March 2022 onward)",
    "Schema_B": "Original 18-column format (January 2022) - ATMs without CRMs label",
    "Schema_C": "Transitional 18-column format (February 2022) - ATMs & CRMs label",
}


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ColumnMapping:
    """Mapping from one physical column position to a canonical column name."""

    position: int
    source_label: str       # human-readable description of the source column
    canonical: str          # target canonical column name


@dataclass
class SchemaMapping:
    """All column mappings for one schema variant."""

    schema_id: str
    description: str
    skip_positions: list[int]
    column_mappings: list[ColumnMapping]
    _pos_to_canonical: dict[int, str] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        self._pos_to_canonical = {m.position: m.canonical for m in self.column_mappings}

    def canonical_for_position(self, position: int) -> str | None:
        return self._pos_to_canonical.get(position)

    @property
    def mapped_positions(self) -> frozenset[int]:
        return frozenset(self._pos_to_canonical.keys())

    @property
    def mapped_canonicals(self) -> frozenset[str]:
        return frozenset(self._pos_to_canonical.values())


# ---------------------------------------------------------------------------
# SchemaMapper
# ---------------------------------------------------------------------------

class SchemaMapper:
    """
    Manages the canonical column mapping for every schema variant.

    First run — generate YAML from built-in domain knowledge::

        mapper = SchemaMapper.from_builtin()
        mapper.save_yaml(Path("config/schema_mapping.yaml"), detector)

    Subsequent runs — load YAML as the editable source of truth::

        mapper = SchemaMapper.from_yaml(Path("config/schema_mapping.yaml"))
    """

    def __init__(self, mappings: dict[str, SchemaMapping]) -> None:
        self._mappings = mappings

    # ------------------------------------------------------------------
    # Constructors
    # ------------------------------------------------------------------

    @classmethod
    def from_builtin(cls) -> "SchemaMapper":
        """Build from the hard-coded per-schema position maps."""
        mappings: dict[str, SchemaMapping] = {}
        for schema_id, pos_map in _POSITION_MAPS.items():
            labels = _SOURCE_LABELS[schema_id]
            col_mappings = [
                ColumnMapping(
                    position=pos,
                    source_label=labels.get(pos, ""),
                    canonical=canonical,
                )
                for pos, canonical in sorted(pos_map.items())
            ]
            mappings[schema_id] = SchemaMapping(
                schema_id=schema_id,
                description=_DESCRIPTIONS.get(schema_id, ""),
                skip_positions=list(_SKIP_POSITIONS.get(schema_id, [])),
                column_mappings=col_mappings,
            )
        logger.debug(
            "SchemaMapper built from built-in maps for %d schemas", len(mappings)
        )
        return cls(mappings)

    @classmethod
    def from_yaml(cls, yaml_path: Path) -> "SchemaMapper":
        """Load mapper from config/schema_mapping.yaml (the editable source of truth)."""
        if not yaml_path.exists():
            raise FileNotFoundError(
                f"schema_mapping.yaml not found: {yaml_path}\n"
                "Run standardize_schema.py once to generate it."
            )
        raw: dict[str, Any] = yaml.safe_load(
            yaml_path.read_text(encoding="utf-8")
        )
        mappings: dict[str, SchemaMapping] = {}
        schema_defs: dict[str, Any] = raw.get("schema_definitions", {})
        for schema_id, defn in schema_defs.items():
            col_mappings = [
                ColumnMapping(
                    position=int(cm["position"]),
                    source_label=str(cm.get("source_label", "")),
                    canonical=str(cm["canonical"]),
                )
                for cm in defn.get("column_mappings", [])
            ]
            mappings[schema_id] = SchemaMapping(
                schema_id=schema_id,
                description=str(defn.get("description", "")),
                skip_positions=list(defn.get("skip_col_positions", [])),
                column_mappings=col_mappings,
            )
        logger.info(
            "SchemaMapper loaded from YAML: %s  (%d schemas)", yaml_path, len(mappings)
        )
        return cls(mappings)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get(self, schema_id: str) -> SchemaMapping:
        if schema_id not in self._mappings:
            raise KeyError(f"No column mapping for schema {schema_id!r}")
        return self._mappings[schema_id]

    def schema_ids(self) -> list[str]:
        return sorted(self._mappings.keys())

    def get_null_columns(self, schema_id: str) -> list[str]:
        """Return canonical data columns absent from schema_id (become NULL after transform)."""
        sm = self.get(schema_id)
        return [
            c for c in CANONICAL_COLUMN_NAMES
            if c not in METADATA_COLUMNS and c not in sm.mapped_canonicals
        ]

    # ------------------------------------------------------------------
    # YAML serialisation
    # ------------------------------------------------------------------

    def save_yaml(
        self,
        yaml_path: Path,
        detector: Any | None = None,
    ) -> None:
        """
        Write config/schema_mapping.yaml.

        Parameters
        ----------
        yaml_path:
            Destination path (parent dirs created automatically).
        detector:
            Optional SchemaDetector instance; when provided, adds file_keys
            and file_count metadata into each schema section.
        """
        yaml_path.parent.mkdir(parents=True, exist_ok=True)

        schema_defs: dict[str, Any] = {}
        for schema_id, sm in sorted(self._mappings.items()):
            null_cols = self.get_null_columns(schema_id)
            file_keys: list[str] = []
            if detector is not None:
                file_keys = sorted(
                    wb.manifest_key
                    for wb in detector.workbooks.values()
                    if wb.schema_id == schema_id
                )

            schema_defs[schema_id] = {
                "description":        sm.description,
                "file_count":         len(file_keys),
                "file_keys":          file_keys,
                "skip_col_positions": sm.skip_positions,
                "null_columns":       null_cols,
                "column_mappings": [
                    {
                        "position":     cm.position,
                        "source_label": cm.source_label,
                        "canonical":    cm.canonical,
                    }
                    for cm in sm.column_mappings
                ],
            }

        payload: dict[str, Any] = {
            "version":     "1.0.0",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "description": (
                "RBI ATM/POS/Card Statistics — canonical column mapping.\n"
                "Modify 'canonical' values to override auto-detected mappings.\n"
                "Re-run standardize_schema.py with --regen-yaml to regenerate from built-in maps."
            ),
            "canonical_columns": list(CANONICAL_COLUMN_NAMES),
            "schema_definitions": schema_defs,
        }

        yaml_path.write_text(
            yaml.dump(
                payload,
                allow_unicode=True,
                sort_keys=False,
                default_flow_style=False,
                width=120,
            ),
            encoding="utf-8",
        )
        logger.info("Schema mapping YAML written: %s", yaml_path)
