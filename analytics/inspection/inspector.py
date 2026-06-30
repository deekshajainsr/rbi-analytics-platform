"""
inspector.py
============
Business-logic layer for the dataset inspection pipeline.

Classes (from lowest to highest abstraction)
--------------------------------------------
DataTypeDetector
    Classifies a sequence of cell values as numeric / text / date / mixed / empty.

HeaderDetector
    Locates the primary header row and the full multi-level header block within
    a worksheet's raw row data.

SchemaClassifier
    Groups :class:`WorkbookInspectionResult` objects by structural fingerprint
    and assigns human-readable schema IDs (``Schema_A``, ``Schema_B``, …).

SheetInspector
    Produces :class:`SheetMetadata` from a :class:`RawSheetData` object.

WorkbookInspector
    Produces :class:`WorkbookInspectionResult` from a file path.

DatasetInspector
    Orchestrates inspection of every file in a directory and returns a
    :class:`DatasetInspectionResult`.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from openpyxl.utils import get_column_letter

from .excel_reader import ExcelReader, RawSheetData, RawWorkbookData
from .models import (
    ColumnMetadata,
    DataType,
    DatasetInspectionResult,
    FileInfo,
    InspectionStatus,
    MergedCellRange,
    QualityWarning,
    SchemaSignature,
    SheetMetadata,
    WarningSeverity,
    WorkbookInspectionResult,
)

logger = logging.getLogger(__name__)

_INSPECTOR_VERSION = "1.0.0"


# ---------------------------------------------------------------------------
# DataTypeDetector
# ---------------------------------------------------------------------------


class DataTypeDetector:
    """
    Classifies a list of cell values as a single :class:`DataType`.

    The classification is majority-rule over the non-null values.

    Parameters
    ----------
    majority_threshold:
        Fraction of non-null values that must belong to one type for it
        to "win".  Defaults to 0.80 (80 %).
    sample_cap:
        Maximum number of values to sample for type detection.
    """

    def __init__(
        self,
        majority_threshold: float = 0.80,
        sample_cap: int = 200,
    ) -> None:
        self._threshold = majority_threshold
        self._cap = sample_cap

    def detect(self, values: Sequence[Any]) -> DataType:
        """
        Return the inferred :class:`DataType` for *values*.

        Parameters
        ----------
        values:
            Cell values (may include ``None``).
        """
        non_null = [v for v in values[: self._cap] if v is not None and v != ""]
        if not non_null:
            return DataType.EMPTY

        counts: dict[DataType, int] = {
            DataType.NUMERIC: 0,
            DataType.TEXT: 0,
            DataType.DATE: 0,
        }

        for val in non_null:
            counts[self._classify_single(val)] += 1

        total = len(non_null)
        dominant = max(counts, key=lambda k: counts[k])

        if counts[dominant] / total >= self._threshold:
            return dominant
        return DataType.MIXED

    @staticmethod
    def _classify_single(val: Any) -> DataType:
        """Map one cell value to its primitive :class:`DataType`."""
        if isinstance(val, bool):
            # bool is a subclass of int — treat as text for readability
            return DataType.TEXT
        if isinstance(val, (int, float)):
            return DataType.NUMERIC
        if hasattr(val, "year"):
            # datetime.datetime and datetime.date both have .year
            return DataType.DATE
        if isinstance(val, str):
            # Attempt numeric coercion (handles "1,234.56" style strings)
            cleaned = val.replace(",", "").replace(" ", "")
            try:
                float(cleaned)
                return DataType.NUMERIC
            except ValueError:
                pass
        return DataType.TEXT


# ---------------------------------------------------------------------------
# HeaderDetector
# ---------------------------------------------------------------------------


class HeaderDetector:
    """
    Locates the primary header row inside the RBI ATM workbook's multi-level
    header block.

    The RBI ATM/POS/Card files use a complex structure:
      * Rows 1–N  : multi-level merged header block
      * Row N+1   : column-index row (contains ``1``, ``2``, ``3`` …)
      * Row N+2+  : section headers and bank data rows

    Detection strategy
    ------------------
    1. The *primary header row* is the topmost row that contains at least
       two non-null, non-numeric text values **and** at least one value that
       includes the word ``"Bank"`` or ``"ATM"`` or ``"PoS"`` (case-insensitive).
       This reliably targets the level-1 header row across all template variants.

    2. The *header block* includes every row from the start of the sheet up to
       and including the row that contains purely sequential integers
       (``1, 2, 3 …``) — which is always the last header row in RBI files.

    3. The *data start row* is the first row **after** the header block where
       a cell contains a bank name (text) AND another cell in the same row
       contains a non-trivial integer.

    Parameters
    ----------
    scan_rows:
        How many rows to examine for header detection.  Default 20.
    """

    _HEADER_KEYWORDS = re.compile(
        r"\b(bank|atm|pos|card|credit|debit|infrastructure|sr\.?\s*no|micro)\b",
        re.IGNORECASE,
    )

    def __init__(self, scan_rows: int = 20) -> None:
        self._scan = scan_rows

    def detect(
        self, rows: list[list[Any]]
    ) -> tuple[int | None, tuple[int, ...], int | None]:
        """
        Analyse *rows* and return:

        Returns
        -------
        tuple of
          - ``primary_header_row``: 1-based index, or ``None``
          - ``header_block_rows``: tuple of 1-based row indices in the block
          - ``data_start_row``: 1-based index of first data row, or ``None``
        """
        if not rows:
            return None, (), None

        limit = min(self._scan, len(rows))
        primary_header: int | None = None
        index_row: int | None = None        # the "1, 2, 3…" row

        # ── Pass 1: find primary header row ───────────────────────────
        for r_idx in range(limit):
            row = rows[r_idx]
            non_null = [v for v in row if v is not None and v != ""]
            if len(non_null) < 2:
                continue
            # All non-null values must be text (not numbers)
            if not all(isinstance(v, str) for v in non_null):
                continue
            row_text = " ".join(str(v) for v in non_null)
            if self._HEADER_KEYWORDS.search(row_text):
                primary_header = r_idx + 1  # 1-based
                break

        # ── Pass 2: find column-index row (all cells are integers 1-N) ─
        for r_idx in range(limit):
            row = rows[r_idx]
            non_null = [v for v in row if v is not None and v != ""]
            if len(non_null) < 3:
                continue
            # All non-null values should be sequential integers starting at 1
            try:
                ints = [int(v) for v in non_null]
                if ints[0] == 1 and ints == list(range(1, len(ints) + 1)):
                    index_row = r_idx + 1  # 1-based
                    break
            except (TypeError, ValueError):
                continue

        # ── Derive header block ─────────────────────────────────────────
        block_end = index_row if index_row is not None else (
            primary_header if primary_header is not None else 0
        )
        header_block: tuple[int, ...] = tuple(range(1, block_end + 1))

        # ── Pass 3: find data start row ─────────────────────────────────
        data_start: int | None = None
        search_start = block_end + 1 if block_end else 1
        for r_idx in range(search_start - 1, len(rows)):
            row = rows[r_idx]
            non_null = [v for v in row if v is not None and v != ""]
            if len(non_null) < 2:
                continue
            has_text = any(isinstance(v, str) and not self._is_numeric_str(v) for v in non_null)
            has_number = any(isinstance(v, (int, float)) or self._is_numeric_str(v) for v in non_null)
            if has_text and has_number:
                data_start = r_idx + 1  # 1-based
                break

        return primary_header, header_block, data_start

    @staticmethod
    def _is_numeric_str(val: Any) -> bool:
        if not isinstance(val, str):
            return False
        try:
            float(val.replace(",", ""))
            return True
        except ValueError:
            return False


# ---------------------------------------------------------------------------
# SheetInspector
# ---------------------------------------------------------------------------


class SheetInspector:
    """
    Produces :class:`SheetMetadata` from a :class:`RawSheetData` object.

    Parameters
    ----------
    reader:
        Reference to the :class:`ExcelReader` used upstream (injected for
        future extension, not used directly here).
    header_detector:
        Instance of :class:`HeaderDetector`.
    type_detector:
        Instance of :class:`DataTypeDetector`.
    """

    def __init__(
        self,
        header_detector: HeaderDetector,
        type_detector: DataTypeDetector,
    ) -> None:
        self._hd = header_detector
        self._td = type_detector

    def inspect(self, raw: RawSheetData, sheet_index: int, active_name: str | None) -> SheetMetadata:
        """
        Inspect *raw* and return a fully-populated :class:`SheetMetadata`.
        """
        warnings: list[QualityWarning] = []
        is_hidden = raw.state != "visible"
        is_active = raw.name == active_name

        # ── Empty sheet check ───────────────────────────────────────────
        is_completely_empty = (
            raw.row_count == 0
            or raw.col_count == 0
            or all(
                all(v is None or v == "" for v in row)
                for row in raw.rows
            )
        )

        if is_completely_empty:
            warnings.append(QualityWarning(
                code="EMPTY_SHEET",
                severity=WarningSeverity.WARNING,
                message=f"Sheet '{raw.name}' contains no data.",
                location=raw.name,
            ))
            return self._empty_sheet_result(raw, sheet_index, is_hidden, is_active, tuple(warnings))

        # ── Header detection ────────────────────────────────────────────
        primary_header_row, header_block_rows, data_start_row = self._hd.detect(raw.rows)

        if primary_header_row is None:
            warnings.append(QualityWarning(
                code="NO_HEADER_DETECTED",
                severity=WarningSeverity.WARNING,
                message=f"Sheet '{raw.name}': could not detect a primary header row.",
                location=raw.name,
            ))

        # ── Extract column names from primary header row ─────────────────
        column_names: tuple[Any, ...]
        if primary_header_row is not None:
            header_row_values = raw.rows[primary_header_row - 1]  # 0-based
            column_names = tuple(header_row_values[: raw.col_count])
        else:
            column_names = tuple([None] * raw.col_count)

        # ── Duplicate column names ───────────────────────────────────────
        non_null_names = [n for n in column_names if n is not None and n != ""]
        name_counts: dict[str, int] = {}
        for n in non_null_names:
            name_counts[str(n)] = name_counts.get(str(n), 0) + 1
        duplicate_names = tuple(k for k, v in name_counts.items() if v > 1)

        if duplicate_names:
            warnings.append(QualityWarning(
                code="DUPLICATE_COLUMN_NAMES",
                severity=WarningSeverity.WARNING,
                message=(
                    f"Sheet '{raw.name}': duplicate column names detected: "
                    f"{duplicate_names}"
                ),
                location=raw.name,
            ))

        # ── Per-column metadata ──────────────────────────────────────────
        data_rows = (
            raw.rows[data_start_row - 1:]
            if data_start_row is not None
            else []
        )
        columns = tuple(
            self._inspect_column(
                col_idx=c,
                letter=raw.col_letters[c] if c < len(raw.col_letters) else get_column_letter(c + 1),
                raw_name=column_names[c] if c < len(column_names) else None,
                data_rows=data_rows,
                duplicate_names=set(duplicate_names),
                sheet_name=raw.name,
            )
            for c in range(raw.col_count)
        )

        # ── Empty rows ───────────────────────────────────────────────────
        empty_row_indices = tuple(
            r + 1
            for r, row in enumerate(raw.rows)
            if all(v is None or v == "" for v in row)
        )

        # ── Empty columns ────────────────────────────────────────────────
        empty_col_letters = tuple(
            col.letter for col in columns if col.is_entirely_empty
        )

        # ── Hidden rows / columns ────────────────────────────────────────
        hidden_row_indices = tuple(d.row_index for d in raw.hidden_rows)
        hidden_col_letters = tuple(d.letter for d in raw.hidden_columns)

        # ── Merged cells ─────────────────────────────────────────────────
        merged_cells = tuple(
            MergedCellRange(
                range_string=m.range_string,
                min_row=m.min_row,
                max_row=m.max_row,
                min_col=m.min_col,
                max_col=m.max_col,
            )
            for m in raw.merged_ranges
        )

        if not non_null_names and not is_completely_empty:
            warnings.append(QualityWarning(
                code="MISSING_HEADERS",
                severity=WarningSeverity.WARNING,
                message=f"Sheet '{raw.name}': header row found but all header cells are empty.",
                location=raw.name,
            ))

        return SheetMetadata(
            name=raw.name,
            index=sheet_index,
            state=raw.state,
            is_hidden=is_hidden,
            is_active=is_active,
            is_completely_empty=False,
            max_row=raw.row_count,
            max_col=raw.col_count,
            header_row_index=primary_header_row,
            header_block_rows=header_block_rows,
            data_start_row=data_start_row,
            column_names=column_names,
            duplicate_column_names=duplicate_names,
            empty_row_indices=empty_row_indices,
            empty_column_letters=empty_col_letters,
            hidden_row_indices=hidden_row_indices,
            hidden_column_letters=hidden_col_letters,
            merged_cells=merged_cells,
            columns=columns,
            warnings=tuple(warnings),
        )

    # ------------------------------------------------------------------
    # Column helper
    # ------------------------------------------------------------------

    def _inspect_column(
        self,
        col_idx: int,
        letter: str,
        raw_name: Any,
        data_rows: list[list[Any]],
        duplicate_names: set[str],
        sheet_name: str,
    ) -> ColumnMetadata:
        """Build :class:`ColumnMetadata` for one column."""
        values = [
            row[col_idx]
            for row in data_rows
            if col_idx < len(row)
        ]

        non_empty = [v for v in values if v is not None and v != ""]
        null_count = len(values) - len(non_empty)
        is_empty = len(non_empty) == 0

        data_type = self._td.detect(values)

        # Unique value count (capped to avoid performance issues)
        try:
            unique_count = len(set(str(v) for v in non_empty[:200]))
        except Exception:
            unique_count = 0

        sample = tuple(non_empty[:5])

        is_dup = (
            raw_name is not None
            and str(raw_name) in duplicate_names
        )

        return ColumnMetadata(
            index=col_idx,
            letter=letter,
            raw_name=raw_name,
            data_type=data_type,
            total_data_rows=len(values),
            non_empty_count=len(non_empty),
            null_count=null_count,
            is_entirely_empty=is_empty,
            is_duplicate_name=is_dup,
            unique_value_count=unique_count,
            sample_values=sample,
        )

    # ------------------------------------------------------------------
    # Empty-sheet fast-path
    # ------------------------------------------------------------------

    @staticmethod
    def _empty_sheet_result(
        raw: RawSheetData,
        sheet_index: int,
        is_hidden: bool,
        is_active: bool,
        warnings: tuple[QualityWarning, ...],
    ) -> SheetMetadata:
        return SheetMetadata(
            name=raw.name,
            index=sheet_index,
            state=raw.state,
            is_hidden=is_hidden,
            is_active=is_active,
            is_completely_empty=True,
            max_row=raw.row_count,
            max_col=raw.col_count,
            header_row_index=None,
            header_block_rows=(),
            data_start_row=None,
            column_names=(),
            duplicate_column_names=(),
            empty_row_indices=(),
            empty_column_letters=(),
            hidden_row_indices=(),
            hidden_column_letters=(),
            merged_cells=(),
            columns=(),
            warnings=warnings,
        )


# ---------------------------------------------------------------------------
# WorkbookInspector
# ---------------------------------------------------------------------------


class WorkbookInspector:
    """
    Orchestrates inspection of a single Excel workbook.

    Parameters
    ----------
    reader:
        :class:`ExcelReader` instance.
    sheet_inspector:
        :class:`SheetInspector` instance.
    """

    def __init__(
        self,
        reader: ExcelReader,
        sheet_inspector: SheetInspector,
    ) -> None:
        self._reader = reader
        self._si = sheet_inspector

    def inspect(
        self,
        path: Path,
        manifest_key: str,
        month: int,
        year: int,
    ) -> WorkbookInspectionResult:
        """
        Read and inspect *path*.

        Parameters
        ----------
        path:
            Absolute path to the ``.XLSX`` file.
        manifest_key:
            Month key from the download manifest (e.g. ``"Jan2022"``).
        month:
            Calendar month (1–12).
        year:
            Calendar year.
        """
        logger.info("Workbook started: %s  [%s]", manifest_key, path.name)

        # ── Read raw data ───────────────────────────────────────────────
        try:
            raw: RawWorkbookData = self._reader.read(path)
        except Exception as exc:
            logger.error("Workbook %s FAILED to read: %s", manifest_key, exc)
            file_info = FileInfo(
                path=path,
                filename=path.name,
                file_size_bytes=path.stat().st_size if path.exists() else 0,
                created_at=None,
                modified_at=None,
            )
            return WorkbookInspectionResult(
                manifest_key=manifest_key,
                month=month,
                year=year,
                file_info=file_info,
                sheet_count=0,
                sheet_names=(),
                sheets=(),
                primary_sheet_index=None,
                schema_fingerprint="",
                schema_id="",
                status=InspectionStatus.ERROR,
                error_message=str(exc),
                warnings=(),
            )

        # ── Inspect each sheet ──────────────────────────────────────────
        wb_warnings: list[QualityWarning] = []
        sheet_metas: list[SheetMetadata] = []

        # Duplicate sheet names check
        if len(raw.sheet_names) != len(set(raw.sheet_names)):
            wb_warnings.append(QualityWarning(
                code="DUPLICATE_SHEET_NAMES",
                severity=WarningSeverity.WARNING,
                message=f"Workbook '{manifest_key}' has duplicate sheet names.",
                location=manifest_key,
            ))

        for raw_sheet in raw.sheets:
            sheet_meta = self._si.inspect(raw_sheet, raw_sheet.index, raw.active_sheet_name)
            sheet_metas.append(sheet_meta)
            for w in sheet_meta.warnings:
                logger.warning("  [%s] %s: %s", manifest_key, w.code, w.message)

        # ── Identify primary sheet ──────────────────────────────────────
        primary_index: int | None = self._find_primary_sheet(sheet_metas)

        # ── Compute schema fingerprint ──────────────────────────────────
        schema_fp = ""
        if primary_index is not None:
            primary = sheet_metas[primary_index]
            schema_fp = self._build_fingerprint(primary)

        # ── Build FileInfo ──────────────────────────────────────────────
        file_info = FileInfo(
            path=raw.path,
            filename=raw.filename,
            file_size_bytes=raw.file_size_bytes,
            created_at=raw.created_at,
            modified_at=raw.modified_at,
        )

        status = (
            InspectionStatus.ERROR
            if any(s == InspectionStatus.ERROR for s in [])  # never True yet
            else (
                InspectionStatus.WARNING
                if wb_warnings or any(s.warnings for s in sheet_metas)
                else InspectionStatus.OK
            )
        )

        result = WorkbookInspectionResult(
            manifest_key=manifest_key,
            month=month,
            year=year,
            file_info=file_info,
            sheet_count=len(raw.sheet_names),
            sheet_names=tuple(raw.sheet_names),
            sheets=tuple(sheet_metas),
            primary_sheet_index=primary_index,
            schema_fingerprint=schema_fp,
            schema_id="",          # assigned later by SchemaClassifier
            status=status,
            error_message=None,
            warnings=tuple(wb_warnings),
        )

        logger.info(
            "Workbook completed: %s  [%s sheets, schema_fp=%r, status=%s]",
            manifest_key, len(sheet_metas), schema_fp[:40], status.value,
        )
        return result

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _find_primary_sheet(sheets: list[SheetMetadata]) -> int | None:
        """
        Return the index of the primary (analysis) sheet.

        Preference order:
        1. First non-hidden, non-empty sheet with a detected header row.
        2. First non-hidden, non-empty sheet.
        3. First non-empty sheet (even if hidden).
        4. First sheet.
        """
        for i, s in enumerate(sheets):
            if not s.is_hidden and not s.is_completely_empty and s.header_row_index:
                return i
        for i, s in enumerate(sheets):
            if not s.is_hidden and not s.is_completely_empty:
                return i
        for i, s in enumerate(sheets):
            if not s.is_completely_empty:
                return i
        return 0 if sheets else None

    @staticmethod
    def _build_fingerprint(sheet: SheetMetadata) -> str:
        """
        Build a normalised pipe-delimited fingerprint from a sheet's
        column names (from the primary header row).

        Normalisation: lowercase + strip.  Does NOT rename values.
        """
        names = [
            (str(n).lower().strip() if n is not None else "")
            for n in sheet.column_names
        ]
        # Also incorporate column count to distinguish schemas with same
        # header labels but different column widths
        return f"cols={sheet.max_col}|" + "|".join(names)


# ---------------------------------------------------------------------------
# SchemaClassifier
# ---------------------------------------------------------------------------


class SchemaClassifier:
    """
    Groups workbooks by their schema fingerprint and assigns
    human-readable IDs (``Schema_A``, ``Schema_B``, …).

    Usage::

        classifier = SchemaClassifier()
        classified = classifier.classify(results)
        schemas    = classifier.schemas
    """

    def __init__(self) -> None:
        self._schemas: dict[str, SchemaSignature] = {}   # fingerprint -> schema
        self._id_counter: int = 0

    @property
    def schemas(self) -> list[SchemaSignature]:
        return list(self._schemas.values())

    def classify(
        self, results: list[WorkbookInspectionResult]
    ) -> list[WorkbookInspectionResult]:
        """
        Assign schema IDs to every result in-place (returns new frozen copies).

        Returns
        -------
        List of :class:`WorkbookInspectionResult` with ``schema_id`` populated.
        """
        # Collect known fingerprints in chronological order
        for result in results:
            if result.status == InspectionStatus.ERROR:
                continue
            fp = result.schema_fingerprint
            if fp and fp not in self._schemas:
                self._id_counter += 1
                label = chr(ord("A") + self._id_counter - 1) if self._id_counter <= 26 else str(self._id_counter)
                schema_id = f"Schema_{label}"

                # Get raw column names from the primary sheet of this result
                raw_names: tuple[Any, ...]
                if result.primary_sheet_index is not None:
                    raw_names = result.sheets[result.primary_sheet_index].column_names
                else:
                    raw_names = ()

                # column_count: number of physical columns
                col_count = (
                    result.sheets[result.primary_sheet_index].max_col
                    if result.primary_sheet_index is not None
                    else 0
                )

                self._schemas[fp] = SchemaSignature(
                    schema_id=schema_id,
                    fingerprint=fp,
                    column_count=col_count,
                    raw_column_names=raw_names,
                    file_count=0,
                    file_keys=[],
                )

            if fp and fp in self._schemas:
                self._schemas[fp].file_count += 1
                self._schemas[fp].file_keys.append(result.manifest_key)

        # Re-build results with schema_id populated
        classified: list[WorkbookInspectionResult] = []
        for result in results:
            fp = result.schema_fingerprint
            sid = self._schemas[fp].schema_id if fp in self._schemas else "Unknown"
            # WorkbookInspectionResult is frozen; replace by constructing a new one
            classified.append(_replace_schema_id(result, sid))

        return classified


def _replace_schema_id(r: WorkbookInspectionResult, schema_id: str) -> WorkbookInspectionResult:
    """Return a new :class:`WorkbookInspectionResult` with ``schema_id`` set."""
    return WorkbookInspectionResult(
        manifest_key=r.manifest_key,
        month=r.month,
        year=r.year,
        file_info=r.file_info,
        sheet_count=r.sheet_count,
        sheet_names=r.sheet_names,
        sheets=r.sheets,
        primary_sheet_index=r.primary_sheet_index,
        schema_fingerprint=r.schema_fingerprint,
        schema_id=schema_id,
        status=r.status,
        error_message=r.error_message,
        warnings=r.warnings,
    )


# ---------------------------------------------------------------------------
# DatasetInspector
# ---------------------------------------------------------------------------


class DatasetInspector:
    """
    Orchestrates inspection of every ``.XLSX`` file in a directory.

    Parameters
    ----------
    data_dir:
        Path to ``data/raw/`` (or any directory containing workbooks).
    manifest_path:
        Path to ``download_manifest.json``.  Used to map filenames to
        month/year metadata.  If missing or unreadable, month/year are
        inferred as ``0``.
    reader:
        :class:`ExcelReader` instance (injected; can be replaced in tests).
    """

    def __init__(
        self,
        data_dir: Path,
        manifest_path: Path,
        reader: ExcelReader | None = None,
    ) -> None:
        self._data_dir = data_dir
        self._manifest_path = manifest_path
        self._reader = reader or ExcelReader()

        # Build header + type detectors once; reuse across all workbooks
        hd = HeaderDetector()
        td = DataTypeDetector()
        self._sheet_inspector = SheetInspector(hd, td)
        self._wb_inspector = WorkbookInspector(self._reader, self._sheet_inspector)
        self._classifier = SchemaClassifier()

    def run(self) -> DatasetInspectionResult:
        """
        Inspect every workbook and return the full :class:`DatasetInspectionResult`.
        """
        manifest = self._load_manifest()
        # filename → (manifest_key, month, year)
        file_meta: dict[str, tuple[str, int, int]] = {
            v["original_filename"]: (k, v["month"], v["year"])
            for k, v in manifest.items()
        }

        xlsx_files = sorted(
            p for p in self._data_dir.iterdir()
            if p.suffix.upper() == ".XLSX" and not p.name.startswith("~")
        )

        logger.info(
            "Dataset inspection started: %d files in %s",
            len(xlsx_files), self._data_dir,
        )

        raw_results: list[WorkbookInspectionResult] = []
        successful = 0
        failed = 0

        for path in xlsx_files:
            key, month, year = file_meta.get(path.name, (path.stem, 0, 0))
            result = self._wb_inspector.inspect(path, key, month, year)
            raw_results.append(result)
            if result.status == InspectionStatus.ERROR:
                failed += 1
            else:
                successful += 1

        # Assign schema IDs across all results
        classified = self._classifier.classify(raw_results)

        # Dataset-level cross-workbook warnings
        dataset_warnings = self._cross_workbook_checks(classified)

        schema_list = sorted(
            self._classifier.schemas,
            key=lambda s: s.schema_id,
        )

        result_obj = DatasetInspectionResult(
            generated_at=datetime.now(tz=timezone.utc),
            inspector_version=_INSPECTOR_VERSION,
            data_directory=self._data_dir,
            total_files=len(xlsx_files),
            successful=successful,
            failed=failed,
            schema_count=len(schema_list),
            schemas=schema_list,
            workbooks=classified,
            dataset_warnings=dataset_warnings,
        )

        logger.info(
            "Dataset inspection complete: %d ok, %d failed, %d schemas detected.",
            successful, failed, len(schema_list),
        )
        return result_obj

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _load_manifest(self) -> dict:
        """Load the download manifest; return empty dict on failure."""
        if not self._manifest_path.exists():
            logger.warning("Manifest not found at %s — month/year will be 0.", self._manifest_path)
            return {}
        try:
            import json
            return json.loads(self._manifest_path.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.error("Could not read manifest: %s", exc)
            return {}

    @staticmethod
    def _cross_workbook_checks(
        results: list[WorkbookInspectionResult],
    ) -> list[QualityWarning]:
        """Produce dataset-level quality warnings."""
        warnings: list[QualityWarning] = []

        failed = [r for r in results if r.status == InspectionStatus.ERROR]
        if failed:
            warnings.append(QualityWarning(
                code="WORKBOOK_READ_ERRORS",
                severity=WarningSeverity.ERROR,
                message=f"{len(failed)} workbook(s) could not be read: "
                        f"{[r.manifest_key for r in failed]}",
                location="dataset",
            ))

        schemas = {r.schema_id for r in results if r.schema_id and r.schema_id != "Unknown"}
        if len(schemas) > 1:
            warnings.append(QualityWarning(
                code="MULTIPLE_SCHEMAS",
                severity=WarningSeverity.WARNING,
                message=(
                    f"Dataset contains {len(schemas)} distinct schema(s): {sorted(schemas)}. "
                    "Column structures differ across months — align before merging."
                ),
                location="dataset",
            ))

        return warnings
