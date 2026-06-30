"""
merger.py
=========
Step 2 of the master dataset build: apply the RBI bank merger / name-change
crosswalk.

Adds two columns to the DataFrame (for ALL rows):

  original_bank_name
      The bank name as it appears in the cleaned source Parquet file.
      Identical to the existing ``bank_name`` column — preserved so the
      original source label is never lost.

  standardized_bank_name
      The modern / successor bank name after applying the crosswalk mapping.
      For banks not in the crosswalk this equals ``original_bank_name``.

Design constraints
------------------
* No rows are removed or modified.
* ``bank_name`` is not touched; the two new columns are always additive.
* The crosswalk maps only *name changes* for the same legal entity (rebranding,
  incorporation changes, abbreviation normalisation).  Genuine mergers where
  one bank is absorbed into another are NOT mapped — the absorbed bank simply
  disappears from the data at the merger date.
* Lookup is case-insensitive on ``source_name``; the stored successor name is
  used verbatim (it defines the canonical casing).
"""

from __future__ import annotations

import csv
import logging
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class MergerResult:
    """Statistics from the BankMerger pass."""

    crosswalk_entries: int = 0
    unique_banks_mapped: int = 0   # distinct source names that hit the crosswalk
    rows_mapped: int = 0           # total rows where standardized != original
    mapped_names: list[tuple[str, str]] = field(default_factory=list)


# ---------------------------------------------------------------------------
# BankMerger
# ---------------------------------------------------------------------------

class BankMerger:
    """
    Applies the bank name crosswalk to produce ``original_bank_name`` and
    ``standardized_bank_name`` columns.

    Parameters
    ----------
    crosswalk_csv:
        Path to ``config/bank_crosswalk.csv``.
        Required columns: ``source_name``, ``successor_name``.
    """

    def __init__(self, crosswalk_csv: Path) -> None:
        self._crosswalk: dict[str, str] = self._load_crosswalk(crosswalk_csv)
        logger.debug("BankMerger: loaded %d crosswalk entries", len(self._crosswalk))

    def apply(
        self, df: pl.DataFrame, label: str = ""
    ) -> tuple[pl.DataFrame, MergerResult]:
        """
        Add ``original_bank_name`` and ``standardized_bank_name`` to *df*.

        Returns ``(enriched_df, result_stats)``.
        """
        result = MergerResult(crosswalk_entries=len(self._crosswalk))

        bank_names: list[str | None] = df["bank_name"].to_list()
        original:     list[str | None] = []
        standardized: list[str | None] = []
        mapped_set: dict[str, str] = {}

        for name in bank_names:
            original.append(name)
            if name is None:
                standardized.append(None)
            else:
                successor = self._crosswalk.get(name.upper())
                if successor is not None and successor != name:
                    standardized.append(successor)
                    mapped_set[name] = successor
                    result.rows_mapped += 1
                else:
                    standardized.append(name)

        result.unique_banks_mapped = len(mapped_set)
        result.mapped_names = sorted(mapped_set.items())

        df = df.with_columns([
            pl.Series("original_bank_name",    original,     dtype=pl.String),
            pl.Series("standardized_bank_name", standardized, dtype=pl.String),
        ])

        logger.debug(
            "%s: entries=%d  unique_mapped=%d  rows_mapped=%d",
            label, result.crosswalk_entries,
            result.unique_banks_mapped, result.rows_mapped,
        )
        return df, result

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _load_crosswalk(path: Path) -> dict[str, str]:
        """
        Load crosswalk CSV.  Keys are UPPERCASED source names for
        case-insensitive lookup; values are successor names verbatim.
        """
        crosswalk: dict[str, str] = {}
        with path.open(newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                src  = row.get("source_name", "").strip()
                succ = row.get("successor_name", "").strip()
                if src and succ and not src.startswith("#"):
                    crosswalk[src.upper()] = succ
        return crosswalk
