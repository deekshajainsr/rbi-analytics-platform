"""
bank_name_cleaner.py
====================
Step 5 of the cleaning pipeline: normalise bank name spelling and formatting.

What this module does
---------------------
1. Strip trailing periods from bank names
   (e.g. ``"CSB BANK LTD."``  →  ``"CSB BANK LTD"``).

2. Apply alias lookups from ``config/bank_name_aliases.csv`` (case-insensitive)
   to fix known spelling/abbreviation inconsistencies
   (e.g. ``"DHANALAKSHMI BANK LTD"``  →  ``"DHANALAXMI BANK LTD"``).

What this module does NOT do
-----------------------------
- Does not map historically merged banks (IDFC Bank ≠ IDFC FIRST BANK).
- Does not remove or merge rows.
- Does not change bank names for non-bank rows (section_header, total, etc.).
- Does not enforce uppercase — canonical names follow the alias CSV.

The alias CSV must have exactly two columns: ``raw_name``, ``canonical_name``.
Blank lines and comment lines starting with ``#`` are ignored.
"""

from __future__ import annotations

import csv
import logging
from dataclasses import dataclass
from pathlib import Path

import polars as pl

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class BankNameCleanResult:
    """Statistics from the BankNameCleaner pass."""

    trailing_dots_removed: int = 0
    aliases_applied: int = 0


# ---------------------------------------------------------------------------
# BankNameCleaner
# ---------------------------------------------------------------------------

class BankNameCleaner:
    """
    Applies spelling/formatting normalisation to the ``bank_name`` column.

    Parameters
    ----------
    aliases_csv:
        Path to ``config/bank_name_aliases.csv``.
        Columns: ``raw_name``, ``canonical_name`` (case-insensitive match on
        raw_name after trailing-period strip).
    """

    def __init__(self, aliases_csv: Path) -> None:
        self._aliases: dict[str, str] = self._load_aliases(aliases_csv)
        logger.debug("BankNameCleaner: loaded %d alias(es)", len(self._aliases))

    def clean(
        self, df: pl.DataFrame, label: str = ""
    ) -> tuple[pl.DataFrame, BankNameCleanResult]:
        """
        Normalise bank_name and return ``(cleaned_df, result_stats)``.
        """
        result = BankNameCleanResult()

        if "bank_name" not in df.columns:
            return df, result

        # Work in Python because row count per workbook is small (< 200 rows)
        # and alias lookup needs to be case-insensitive.
        names: list[str | None] = df["bank_name"].to_list()
        row_types: list[str | None] = (
            df["row_type"].to_list() if "row_type" in df.columns
            else ["bank"] * len(df)
        )

        cleaned: list[str | None] = []
        for name, row_type in zip(names, row_types):
            if name is None or row_type != "bank":
                cleaned.append(name)
                continue

            new_name = name

            # Step 1: strip trailing period
            if new_name.endswith("."):
                new_name = new_name.rstrip(".")
                result.trailing_dots_removed += 1

            # Step 2: alias lookup (case-insensitive)
            alias = self._aliases.get(new_name.lower())
            if alias is not None:
                new_name = alias
                result.aliases_applied += 1

            cleaned.append(new_name)

        df = df.with_columns(
            pl.Series("bank_name", cleaned, dtype=pl.String)
        )

        logger.debug(
            "%s: trailing_dots_removed=%d  aliases_applied=%d",
            label, result.trailing_dots_removed, result.aliases_applied,
        )
        return df, result

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _load_aliases(path: Path) -> dict[str, str]:
        """
        Load alias CSV.  Keys are lowercased raw names for case-insensitive
        lookup; values are canonical names as written in the CSV.
        """
        aliases: dict[str, str] = {}
        with path.open(newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                raw = row.get("raw_name", "").strip()
                canonical = row.get("canonical_name", "").strip()
                if raw and canonical and not raw.startswith("#"):
                    aliases[raw.lower()] = canonical
        return aliases
