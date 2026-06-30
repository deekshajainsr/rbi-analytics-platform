"""
exporter.py
===========
Step 5 of the master dataset build: export the master DataFrame to disk.

Outputs
-------
master_bank_statistics.parquet
    Full fidelity; preserves all polars dtypes (Date, Int16, Int64, Float64).

master_bank_statistics.csv
    Human-readable text export; Date columns serialised as ISO-8601 strings.
    Note: Float64 values may show floating-point representation artefacts
    in CSV (e.g. 67927.65127000001) — use the Parquet file for analysis.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import polars as pl

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class ExportResult:
    """Paths and sizes of the exported files."""

    parquet_path: Path | None = None
    csv_path: Path | None = None
    rows_exported: int = 0
    columns_exported: int = 0
    parquet_size_bytes: int = 0
    csv_size_bytes: int = 0


# ---------------------------------------------------------------------------
# MasterDatasetExporter
# ---------------------------------------------------------------------------

class MasterDatasetExporter:
    """
    Exports the master DataFrame to Parquet and CSV.

    Parameters
    ----------
    output_dir:
        Directory to write the output files (created if absent).
    """

    def __init__(self, output_dir: Path) -> None:
        self._output_dir = output_dir

    def export(
        self, df: pl.DataFrame, label: str = ""
    ) -> ExportResult:
        """
        Write *df* to both Parquet and CSV.

        Returns ``ExportResult`` with paths and file sizes.
        """
        self._output_dir.mkdir(parents=True, exist_ok=True)
        result = ExportResult(
            rows_exported=len(df),
            columns_exported=len(df.columns),
        )

        # ── Parquet ───────────────────────────────────────────────────
        parquet_path = self._output_dir / "master_bank_statistics.parquet"
        df.write_parquet(str(parquet_path))
        result.parquet_path = parquet_path
        result.parquet_size_bytes = parquet_path.stat().st_size
        logger.info(
            "Parquet written: %s  (%.1f KB)",
            parquet_path, result.parquet_size_bytes / 1024,
        )

        # ── CSV ───────────────────────────────────────────────────────
        csv_path = self._output_dir / "master_bank_statistics.csv"
        df.write_csv(str(csv_path))
        result.csv_path = csv_path
        result.csv_size_bytes = csv_path.stat().st_size
        logger.info(
            "CSV written: %s  (%.1f KB)",
            csv_path, result.csv_size_bytes / 1024,
        )

        logger.info(
            "%s: exported %d rows × %d columns",
            label, result.rows_exported, result.columns_exported,
        )
        return result
