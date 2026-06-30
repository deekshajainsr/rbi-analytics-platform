"""
models.py
=========
Immutable dataclass models for the RBI ATM/POS/Card dataset inspection pipeline.

All models are read-only value objects.  No business logic lives here —
they are pure data containers used by the inspection and reporting layers.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class DataType(str, Enum):
    """Inferred data type for a worksheet column."""

    NUMERIC = "numeric"
    TEXT = "text"
    DATE = "date"
    MIXED = "mixed"
    EMPTY = "empty"


class WarningSeverity(str, Enum):
    """Severity level for a quality warning."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class InspectionStatus(str, Enum):
    """Overall result status for a workbook inspection."""

    OK = "ok"
    WARNING = "warning"
    ERROR = "error"


# ---------------------------------------------------------------------------
# Quality warnings
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class QualityWarning:
    """
    A single quality observation raised during inspection.

    Attributes
    ----------
    code:
        Short machine-readable identifier (e.g. ``DUPLICATE_COLUMN``).
    severity:
        :class:`WarningSeverity` level.
    message:
        Human-readable description.
    location:
        Identifier of the source location — workbook key, sheet name,
        or cell address (e.g. ``"Jan2022 / Sheet1 / col B"``).
    """

    code: str
    severity: WarningSeverity
    message: str
    location: str


# ---------------------------------------------------------------------------
# File-level metadata
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FileInfo:
    """
    OS-level metadata for a single Excel workbook.

    Attributes
    ----------
    path:
        Absolute path to the file.
    filename:
        Bare filename (no directory).
    file_size_bytes:
        Size on disk in bytes.
    created_at:
        File creation timestamp (platform-specific; ``None`` if unavailable).
    modified_at:
        File last-modified timestamp.
    """

    path: Path
    filename: str
    file_size_bytes: int
    created_at: datetime | None
    modified_at: datetime | None


# ---------------------------------------------------------------------------
# Column-level metadata
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ColumnMetadata:
    """
    Inspection result for a single column within a sheet.

    Attributes
    ----------
    index:
        Zero-based column index.
    letter:
        Excel column letter (``"A"``, ``"B"``, … ``"AC"``).
    raw_name:
        The raw cell value from the detected header row.
        ``None`` if the header cell was empty.
    data_type:
        Inferred :class:`DataType` based on sampled data values.
    total_data_rows:
        Number of rows inspected below the header (the data block).
    non_empty_count:
        Number of data cells that are not ``None`` / empty string.
    null_count:
        Number of data cells that are ``None`` or empty string.
    is_entirely_empty:
        ``True`` when ``non_empty_count == 0``.
    is_duplicate_name:
        ``True`` when this column name appears more than once in the header row.
    unique_value_count:
        Count of distinct non-null values (capped at 200 for performance).
    sample_values:
        Up to five representative non-null cell values.
    """

    index: int
    letter: str
    raw_name: Any
    data_type: DataType
    total_data_rows: int
    non_empty_count: int
    null_count: int
    is_entirely_empty: bool
    is_duplicate_name: bool
    unique_value_count: int
    sample_values: tuple[Any, ...]


# ---------------------------------------------------------------------------
# Merged-cell range
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MergedCellRange:
    """
    Represents one merged-cell region inside a worksheet.

    Attributes
    ----------
    range_string:
        Excel range notation, e.g. ``"B2:D4"``.
    min_row:
        Top row (1-based).
    max_row:
        Bottom row (1-based).
    min_col:
        Left column (1-based integer).
    max_col:
        Right column (1-based integer).
    """

    range_string: str
    min_row: int
    max_row: int
    min_col: int
    max_col: int


# ---------------------------------------------------------------------------
# Sheet-level metadata
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SheetMetadata:
    """
    Full inspection result for one worksheet.

    Attributes
    ----------
    name:
        Sheet tab name.
    index:
        Zero-based position within the workbook.
    state:
        Visibility state: ``"visible"``, ``"hidden"``, or ``"veryHidden"``.
    is_hidden:
        ``True`` when state is not ``"visible"``.
    is_active:
        ``True`` when this is the workbook's active sheet.
    is_completely_empty:
        ``True`` when no cell in the sheet holds a non-null value.
    max_row:
        Highest row index with any content (openpyxl ``max_row``).
    max_col:
        Highest column index with any content (openpyxl ``max_column``).
    header_row_index:
        1-based row number of the detected primary header row.
        ``None`` if no header could be identified.
    header_block_rows:
        All 1-based row numbers that form the multi-level header block
        (rows above and including the primary header row).
    data_start_row:
        1-based row number of the first row that contains bank-level data.
        ``None`` if the sheet is empty or only headers are present.
    column_names:
        Raw header cell values from the primary header row, left-to-right.
        Includes ``None`` for empty header cells.
    duplicate_column_names:
        Header values that appear more than once (ignoring ``None``).
    empty_row_indices:
        1-based indices of rows where every cell is ``None`` or empty.
    empty_column_letters:
        Excel letters of columns where every cell below the header is empty.
    hidden_row_indices:
        1-based indices of rows explicitly hidden in the worksheet.
    hidden_column_letters:
        Excel letters of columns explicitly hidden in the worksheet.
    merged_cells:
        All merged-cell regions.
    columns:
        Per-column inspection results, one entry per column up to ``max_col``.
    warnings:
        Quality warnings raised for this sheet.
    """

    name: str
    index: int
    state: str
    is_hidden: bool
    is_active: bool
    is_completely_empty: bool
    max_row: int
    max_col: int
    header_row_index: int | None
    header_block_rows: tuple[int, ...]
    data_start_row: int | None
    column_names: tuple[Any, ...]
    duplicate_column_names: tuple[str, ...]
    empty_row_indices: tuple[int, ...]
    empty_column_letters: tuple[str, ...]
    hidden_row_indices: tuple[int, ...]
    hidden_column_letters: tuple[str, ...]
    merged_cells: tuple[MergedCellRange, ...]
    columns: tuple[ColumnMetadata, ...]
    warnings: tuple[QualityWarning, ...]


# ---------------------------------------------------------------------------
# Schema signature
# ---------------------------------------------------------------------------


@dataclass
class SchemaSignature:
    """
    A structural fingerprint shared by one or more workbooks.

    Two workbooks belong to the same schema when their normalised column-name
    tuples (from the primary header row of their primary sheet) are identical.

    Attributes
    ----------
    schema_id:
        Human-readable label assigned by the classifier (``"Schema_A"``, …).
    fingerprint:
        Pipe-delimited normalised column names used as the grouping key.
    column_count:
        Number of physical columns in the primary sheet.
    raw_column_names:
        Original header values (pre-normalisation), from the first file
        that introduced this schema.
    file_count:
        Number of workbooks that share this schema.
    file_keys:
        Month keys (e.g. ``["Jan2022", "Feb2022"]``) of matching workbooks.
    """

    schema_id: str
    fingerprint: str
    column_count: int
    raw_column_names: tuple[Any, ...]
    file_count: int = 0
    file_keys: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Workbook inspection result
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WorkbookInspectionResult:
    """
    Complete inspection result for one Excel workbook.

    Attributes
    ----------
    manifest_key:
        Month key from the download manifest (e.g. ``"Jan2022"``).
    month:
        Calendar month number (1–12).
    year:
        Calendar year (e.g. 2022).
    file_info:
        OS-level :class:`FileInfo`.
    sheet_count:
        Total number of sheets (including hidden).
    sheet_names:
        All sheet tab names in order.
    sheets:
        Full :class:`SheetMetadata` for every sheet.
    primary_sheet_index:
        Index into ``sheets`` of the designated primary (analysis) sheet.
        ``None`` if no usable sheet could be identified.
    schema_fingerprint:
        Normalised fingerprint string used for schema grouping.
        Empty string when no header was found.
    schema_id:
        Human-readable schema label (e.g. ``"Schema_A"``).
        Populated after all workbooks are grouped.
    status:
        Overall :class:`InspectionStatus`.
    error_message:
        Exception message when ``status == ERROR``; ``None`` otherwise.
    warnings:
        Workbook-level quality warnings (sheet-level warnings live in
        :attr:`sheets`).
    """

    manifest_key: str
    month: int
    year: int
    file_info: FileInfo
    sheet_count: int
    sheet_names: tuple[str, ...]
    sheets: tuple[SheetMetadata, ...]
    primary_sheet_index: int | None
    schema_fingerprint: str
    schema_id: str
    status: InspectionStatus
    error_message: str | None
    warnings: tuple[QualityWarning, ...]


# ---------------------------------------------------------------------------
# Dataset-level result
# ---------------------------------------------------------------------------


@dataclass
class DatasetInspectionResult:
    """
    Aggregated inspection result for the entire dataset.

    Attributes
    ----------
    generated_at:
        UTC timestamp of when the inspection run completed.
    inspector_version:
        Version string for the inspector module.
    data_directory:
        Path to the raw data directory that was inspected.
    total_files:
        Number of Excel files discovered.
    successful:
        Number of workbooks inspected without a fatal error.
    failed:
        Number of workbooks where inspection raised an unhandled exception.
    schema_count:
        Number of distinct schema signatures found.
    schemas:
        One :class:`SchemaSignature` per distinct schema.
    workbooks:
        Ordered list of :class:`WorkbookInspectionResult`,
        one per input file.
    dataset_warnings:
        Cross-workbook quality warnings.
    """

    generated_at: datetime
    inspector_version: str
    data_directory: Path
    total_files: int
    successful: int
    failed: int
    schema_count: int
    schemas: list[SchemaSignature] = field(default_factory=list)
    workbooks: list[WorkbookInspectionResult] = field(default_factory=list)
    dataset_warnings: list[QualityWarning] = field(default_factory=list)


# ---------------------------------------------------------------------------
# JSON serialisation helper
# ---------------------------------------------------------------------------


def _serialise(obj: Any) -> Any:
    """Recursively convert a model tree into a JSON-serialisable structure."""
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {k: _serialise(v) for k, v in dataclasses.asdict(obj).items()}
    if isinstance(obj, Enum):
        return obj.value
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, (list, tuple)):
        return [_serialise(i) for i in obj]
    if isinstance(obj, dict):
        return {k: _serialise(v) for k, v in obj.items()}
    return obj
