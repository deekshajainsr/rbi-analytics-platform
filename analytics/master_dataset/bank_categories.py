"""
bank_categories.py
==================
Step 3 of the master dataset build: assign each bank row to an RBI category.

Valid categories (as defined by RBI)
--------------------------------------
  Public Sector
  Private Sector
  Foreign
  Payments Bank
  Small Finance Bank

Adds one column:

  bank_category
      Category string for ``row_type == 'bank'`` rows.
      ``null`` for all other row types (section_header, total, footnote, empty).
      ``"Unknown"`` for bank rows whose ``standardized_bank_name`` is not found
      in the categories config — these are reported in the result so the CSV
      can be extended.

Lookup key is ``standardized_bank_name`` (after crosswalk), making category
assignment stable across bank name changes within the same legal entity.
"""

from __future__ import annotations

import csv
import logging
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl

logger = logging.getLogger(__name__)

_VALID_CATEGORIES: frozenset[str] = frozenset({
    "Public Sector",
    "Private Sector",
    "Foreign",
    "Payments Bank",
    "Small Finance Bank",
})


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class CategoryResult:
    """Statistics from the BankCategorizer pass."""

    categories_loaded: int = 0
    banks_categorized: int = 0          # unique banks with a known category
    banks_unknown: int = 0              # unique banks with "Unknown"
    unknown_bank_names: list[str] = field(default_factory=list)
    category_bank_counts: dict[str, int] = field(default_factory=dict)   # category → unique bank names
    category_row_counts: dict[str, int] = field(default_factory=dict)    # category → row count


# ---------------------------------------------------------------------------
# BankCategorizer
# ---------------------------------------------------------------------------

class BankCategorizer:
    """
    Assigns bank rows to their RBI category using the categories CSV.

    Parameters
    ----------
    categories_csv:
        Path to ``config/bank_categories.csv``.
        Required columns: ``standardized_bank_name``, ``bank_category``.
    """

    def __init__(self, categories_csv: Path) -> None:
        self._categories: dict[str, str] = self._load_categories(categories_csv)
        logger.debug(
            "BankCategorizer: loaded %d entries", len(self._categories)
        )

    def apply(
        self, df: pl.DataFrame, label: str = ""
    ) -> tuple[pl.DataFrame, CategoryResult]:
        """
        Add ``bank_category`` column to *df* and return stats.

        Returns ``(enriched_df, result_stats)``.
        """
        result = CategoryResult(categories_loaded=len(self._categories))

        row_types:  list[str | None] = df["row_type"].to_list()
        std_names:  list[str | None] = df["standardized_bank_name"].to_list()
        categories: list[str | None] = []

        cat_bank_sets: dict[str, set[str]] = {}
        cat_row_counts: dict[str, int] = {}
        unknown_banks: set[str] = set()

        for rt, name in zip(row_types, std_names):
            if rt != "bank" or name is None:
                categories.append(None)
                continue

            cat = self._categories.get(name)
            if cat is None:
                categories.append("Unknown")
                unknown_banks.add(name)
                cat_bank_sets.setdefault("Unknown", set()).add(name)
                cat_row_counts["Unknown"] = cat_row_counts.get("Unknown", 0) + 1
            else:
                categories.append(cat)
                cat_bank_sets.setdefault(cat, set()).add(name)
                cat_row_counts[cat] = cat_row_counts.get(cat, 0) + 1

        df = df.with_columns(
            pl.Series("bank_category", categories, dtype=pl.String)
        )

        result.banks_categorized  = sum(
            len(v) for k, v in cat_bank_sets.items() if k != "Unknown"
        )
        result.banks_unknown      = len(unknown_banks)
        result.unknown_bank_names = sorted(unknown_banks)
        result.category_bank_counts = {k: len(v) for k, v in sorted(cat_bank_sets.items())}
        result.category_row_counts  = dict(sorted(cat_row_counts.items()))

        if unknown_banks:
            logger.warning(
                "%s: %d bank(s) with unknown category: %s",
                label, len(unknown_banks), sorted(unknown_banks),
            )
        logger.debug(
            "%s: categorized=%d  unknown=%d  distribution=%s",
            label, result.banks_categorized, result.banks_unknown,
            result.category_row_counts,
        )
        return df, result

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _load_categories(path: Path) -> dict[str, str]:
        """Load categories CSV.  Validates that all categories are recognised."""
        cats: dict[str, str] = {}
        with path.open(newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                name = row.get("standardized_bank_name", "").strip()
                cat  = row.get("bank_category", "").strip()
                if not name or not cat or name.startswith("#"):
                    continue
                if cat not in _VALID_CATEGORIES:
                    logger.warning(
                        "Unrecognised category %r for bank %r — skipping", cat, name
                    )
                    continue
                cats[name] = cat
        return cats
