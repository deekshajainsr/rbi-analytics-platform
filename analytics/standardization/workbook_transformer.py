"""
workbook_transformer.py
=======================
Transforms raw Excel workbooks into canonical-schema polars DataFrames.

For each workbook the transformer:
  1. Reads raw data rows from the Excel file using openpyxl (starting at the
     per-workbook ``data_start_row`` from the inspection report).
  2. Drops skip-positions (empty / structural columns).
  3. Renames positional columns to canonical names.
  4. Adds NULL columns for canonical data columns absent from this schema.
  5. Prepends metadata columns (manifest_key, year, month, source_schema).
  6. Reorders all columns into the canonical order.

All cell values are stored as ``pl.String`` — types are preserved exactly as
read from the workbook. Type casting belongs to the downstream cleaning module.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import openpyxl
import polars as pl
from openpyxl.cell import MergedCell

from analytics.standardization.canonical_schema import (
    CANONICAL_COLUMN_NAMES,
    METADATA_COLUMNS,
)
from analytics.standardization.schema_detector import WorkbookSchemaInfo
from analytics.standardization.schema_mapper import SchemaMapper

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Result dataclasses
# ---------------------------------------------------------------------------

@dataclass
class ColumnAudit:
    """Audit record for one mapped column (included in TransformResult)."""

    position: int
    source_label: str
    canonical: str
    mapped: bool    # False when the expected position was out of bounds


@dataclass
class TransformResult:
    """Result of transforming one workbook."""

    manifest_key: str
    schema_id: str
    status: str                     # "ok" | "error"
    error_message: str | None
    df: pl.DataFrame | None
    mapped_columns: list[ColumnAudit]
    null_columns: list[str]         # canonical cols added as NULL
    skipped_positions: list[int]    # physical positions dropped from the workbook
    row_count: int
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# WorkbookTransformer
# ---------------------------------------------------------------------------

class WorkbookTransformer:
    """
    Reads and standardises every workbook in a dataset.

    Parameters
    ----------
    mapper:
        :class:`SchemaMapper` holding per-schema column-position mappings.
    data_dir:
        Directory containing raw ``.XLSX`` workbook files.
    """

    def __init__(self, mapper: SchemaMapper, data_dir: Path) -> None:
        self._mapper   = mapper
        self._data_dir = data_dir

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def transform(self, info: WorkbookSchemaInfo) -> TransformResult:
        """Transform a single workbook. Never raises — errors go into TransformResult."""
        logger.info(
            "Transforming %-12s  [%s]  %s",
            info.manifest_key, info.schema_id, info.filename,
        )
        try:
            return self._transform(info)
        except Exception as exc:
            logger.error(
                "Transform failed for %s: %s", info.manifest_key, exc, exc_info=True
            )
            return TransformResult(
                manifest_key=info.manifest_key,
                schema_id=info.schema_id,
                status="error",
                error_message=str(exc),
                df=None,
                mapped_columns=[],
                null_columns=[],
                skipped_positions=[],
                row_count=0,
            )

    def transform_all(
        self, infos: list[WorkbookSchemaInfo]
    ) -> list[TransformResult]:
        """Transform every workbook in ``infos`` and return results in the same order."""
        return [self.transform(info) for info in infos]

    # ------------------------------------------------------------------
    # Core transform logic
    # ------------------------------------------------------------------

    def _transform(self, info: WorkbookSchemaInfo) -> TransformResult:
        sm   = self._mapper.get(info.schema_id)
        path = self._data_dir / info.filename
        warnings: list[str] = []

        # ── 1. Read raw rows from Excel ────────────────────────────────
        rows = self._read_rows(path, info)

        if not rows:
            warnings.append("No data rows found after header block")
            return TransformResult(
                manifest_key=info.manifest_key,
                schema_id=info.schema_id,
                status="ok",
                error_message=None,
                df=self._empty_canonical_df(),
                mapped_columns=[],
                null_columns=self._mapper.get_null_columns(info.schema_id),
                skipped_positions=sm.skip_positions,
                row_count=0,
                warnings=warnings,
            )

        # ── 2. Build polars DataFrame with positional column names ─────
        n_cols = len(rows[0])
        pos_names = [f"_pos_{i}" for i in range(n_cols)]
        df = pl.DataFrame(
            rows,
            schema={c: pl.String for c in pos_names},
            orient="row",
        )

        # ── 3. Drop skip positions ─────────────────────────────────────
        skip_cols = [f"_pos_{p}" for p in sm.skip_positions if p < n_cols]
        if skip_cols:
            df = df.drop(skip_cols)

        # ── 4. Rename mapped positions → canonical names ───────────────
        rename_map: dict[str, str] = {}
        audit: list[ColumnAudit] = []

        for cm in sm.column_mappings:
            pos_col = f"_pos_{cm.position}"
            if pos_col in df.columns:
                rename_map[pos_col] = cm.canonical
                audit.append(ColumnAudit(
                    position=cm.position,
                    source_label=cm.source_label,
                    canonical=cm.canonical,
                    mapped=True,
                ))
            else:
                logger.warning(
                    "%s: expected column at position %d (max=%d) — not found",
                    info.manifest_key, cm.position, n_cols - 1,
                )
                warnings.append(
                    f"Position {cm.position} ({cm.source_label!r}) out of range"
                )
                audit.append(ColumnAudit(
                    position=cm.position,
                    source_label=cm.source_label,
                    canonical=cm.canonical,
                    mapped=False,
                ))

        df = df.rename(rename_map)

        # Drop leftover positional columns that had no canonical mapping
        leftover = [c for c in df.columns if c.startswith("_pos_")]
        if leftover:
            df = df.drop(leftover)

        # ── 5. Add NULL columns for absent canonical data columns ──────
        null_cols = self._mapper.get_null_columns(info.schema_id)
        for col in null_cols:
            df = df.with_columns(pl.lit(None).cast(pl.String).alias(col))

        # ── 6. Prepend metadata columns ────────────────────────────────
        df = df.with_columns([
            pl.lit(info.manifest_key).alias("manifest_key"),
            pl.lit(str(info.year)).alias("year"),
            pl.lit(str(info.month)).alias("month"),
            pl.lit(info.schema_id).alias("source_schema"),
        ])

        # ── 7. Reorder to exact canonical column order ─────────────────
        df = df.select(list(CANONICAL_COLUMN_NAMES))

        return TransformResult(
            manifest_key=info.manifest_key,
            schema_id=info.schema_id,
            status="ok",
            error_message=None,
            df=df,
            mapped_columns=audit,
            null_columns=null_cols,
            skipped_positions=sm.skip_positions,
            row_count=len(df),
            warnings=warnings,
        )

    # ------------------------------------------------------------------
    # Excel I/O
    # ------------------------------------------------------------------

    def _read_rows(
        self, path: Path, info: WorkbookSchemaInfo
    ) -> list[list[str | None]]:
        """
        Open *path* and read all data rows starting at ``info.data_start_row``.

        - MergedCell overflow cells → None
        - Strings are stripped; empty strings → None
        - All other values → str(value)
        """
        wb = openpyxl.load_workbook(str(path), data_only=True, read_only=False)
        try:
            ws = wb[info.primary_sheet_name]
            rows: list[list[str | None]] = []

            for row_cells in ws.iter_rows(
                min_row=info.data_start_row,
                max_row=info.max_row,
                min_col=1,
                max_col=info.max_col,
                values_only=False,
            ):
                row_vals: list[str | None] = []
                for cell in row_cells:
                    if isinstance(cell, MergedCell):
                        row_vals.append(None)
                        continue
                    v = cell.value
                    if v is None:
                        row_vals.append(None)
                    elif isinstance(v, str):
                        stripped = v.strip()
                        row_vals.append(stripped if stripped else None)
                    else:
                        row_vals.append(str(v))
                rows.append(row_vals)
        finally:
            wb.close()

        return rows

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _empty_canonical_df() -> pl.DataFrame:
        return pl.DataFrame(
            schema={c: pl.String for c in CANONICAL_COLUMN_NAMES}
        )
