"""
excel_reader.py
===============
Low-level adapter over openpyxl.

This module is the **only** place in the inspection pipeline that imports
openpyxl.  It exposes typed data structures to the caller and hides all
openpyxl API details.  No business logic, no detection algorithms — only
faithful extraction of what the workbook contains.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl import load_workbook
from openpyxl.cell import MergedCell
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Raw data containers (internal — not exported as part of the public API)
# ---------------------------------------------------------------------------


@dataclass
class RawColumnDimension:
    """Hidden / width metadata for one column."""

    letter: str
    hidden: bool
    width: float | None


@dataclass
class RawRowDimension:
    """Hidden / height metadata for one row."""

    row_index: int      # 1-based
    hidden: bool
    height: float | None


@dataclass
class RawMergedRange:
    """A merged-cell region as parsed from the workbook XML."""

    range_string: str
    min_row: int
    max_row: int
    min_col: int
    max_col: int


@dataclass
class RawSheetData:
    """
    All raw data extracted from one worksheet.

    ``rows`` is a list of rows; each row is a list of cell values
    (``None`` for empty / merged overflow cells).

    ``row_count`` / ``col_count`` reflect openpyxl's ``max_row`` /
    ``max_column``.  These match ``len(rows)`` and ``len(rows[0])``
    respectively, but are kept explicit for clarity.
    """

    name: str
    index: int
    state: str                      # "visible" | "hidden" | "veryHidden"
    is_active: bool
    row_count: int                  # openpyxl max_row
    col_count: int                  # openpyxl max_column
    rows: list[list[Any]]           # [row_index][col_index], 0-based
    merged_ranges: list[RawMergedRange]
    hidden_rows: list[RawRowDimension]
    hidden_columns: list[RawColumnDimension]
    col_letters: list[str]          # Excel letter per column (len == col_count)


@dataclass
class RawWorkbookData:
    """All raw data extracted from one Excel file."""

    path: Path
    filename: str
    file_size_bytes: int
    created_at: datetime | None
    modified_at: datetime | None
    sheet_names: list[str]
    active_sheet_name: str | None
    sheets: list[RawSheetData]


# ---------------------------------------------------------------------------
# ExcelReader
# ---------------------------------------------------------------------------


class ExcelReader:
    """
    Stateless adapter that reads Excel workbooks and returns :class:`RawWorkbookData`.

    The caller is responsible for error handling around :meth:`read`.

    Parameters
    ----------
    scan_hidden_dims:
        When ``True`` (default), scan row/column dimensions for hidden flags.
        This requires opening the workbook without ``read_only=True`` and is
        slightly slower — still fine for ~30 KB files.
    """

    def __init__(self, scan_hidden_dims: bool = True) -> None:
        self._scan_hidden = scan_hidden_dims

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def read(self, path: Path) -> RawWorkbookData:
        """
        Open *path* and return all raw data needed by the inspection layer.

        Raises
        ------
        FileNotFoundError
            When *path* does not exist.
        openpyxl.utils.exceptions.InvalidFileException
            When the file is not a valid XLSX workbook.
        """
        if not path.exists():
            raise FileNotFoundError(f"Workbook not found: {path}")

        logger.debug("Opening workbook: %s", path.name)

        file_info = self._read_file_info(path)

        # Use data_only=True so formula cells expose their cached result value.
        wb = load_workbook(str(path), data_only=True, read_only=False)

        active_name: str | None = None
        try:
            active_ws = wb.active
            active_name = active_ws.title if active_ws is not None else None
        except Exception:
            pass

        sheets: list[RawSheetData] = []
        for idx, name in enumerate(wb.sheetnames):
            ws = wb[name]
            raw = self._read_sheet(ws, idx, name == active_name)
            sheets.append(raw)
            logger.debug(
                "  Sheet[%d] %r: %d rows × %d cols, %d merged ranges",
                idx, name, raw.row_count, raw.col_count, len(raw.merged_ranges),
            )

        wb.close()

        return RawWorkbookData(
            path=path,
            filename=path.name,
            file_size_bytes=file_info["size"],
            created_at=file_info["created_at"],
            modified_at=file_info["modified_at"],
            sheet_names=list(wb.sheetnames),
            active_sheet_name=active_name,
            sheets=sheets,
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _read_file_info(path: Path) -> dict[str, Any]:
        stat = path.stat()
        created_at: datetime | None = None
        modified_at: datetime | None = None
        try:
            modified_at = datetime.fromtimestamp(stat.st_mtime)
        except (OSError, OverflowError, ValueError):
            pass
        try:
            # st_ctime is creation time on Windows, metadata-change on POSIX
            created_at = datetime.fromtimestamp(stat.st_ctime)
        except (OSError, OverflowError, ValueError):
            pass
        return {
            "size": stat.st_size,
            "created_at": created_at,
            "modified_at": modified_at,
        }

    def _read_sheet(
        self, ws: Worksheet, index: int, is_active: bool
    ) -> RawSheetData:
        """Extract all data from a single worksheet."""
        state: str = getattr(ws, "sheet_state", "visible") or "visible"

        row_count: int = ws.max_row or 0
        col_count: int = ws.max_column or 0

        # Build the cell-value grid as a plain list-of-lists.
        # MergedCell overflow cells are replaced with None.
        rows: list[list[Any]] = []
        col_letters: list[str] = [
            get_column_letter(c) for c in range(1, col_count + 1)
        ]

        for row_cells in ws.iter_rows(
            min_row=1, max_row=row_count,
            min_col=1, max_col=col_count,
        ):
            row_vals: list[Any] = []
            for cell in row_cells:
                if isinstance(cell, MergedCell):
                    row_vals.append(None)
                else:
                    val = cell.value
                    # Strip trailing/leading whitespace from strings
                    if isinstance(val, str):
                        val = val.strip() or None
                    row_vals.append(val)
            rows.append(row_vals)

        merged_ranges = self._read_merged_ranges(ws)
        hidden_rows, hidden_cols = self._read_hidden_dims(ws, row_count, col_letters)

        return RawSheetData(
            name=ws.title,
            index=index,
            state=state,
            is_active=is_active,
            row_count=row_count,
            col_count=col_count,
            rows=rows,
            merged_ranges=merged_ranges,
            hidden_rows=hidden_rows,
            hidden_columns=hidden_cols,
            col_letters=col_letters,
        )

    @staticmethod
    def _read_merged_ranges(ws: Worksheet) -> list[RawMergedRange]:
        ranges: list[RawMergedRange] = []
        for merge in ws.merged_cells.ranges:
            ranges.append(
                RawMergedRange(
                    range_string=str(merge),
                    min_row=merge.min_row,
                    max_row=merge.max_row,
                    min_col=merge.min_col,
                    max_col=merge.max_col,
                )
            )
        return ranges

    def _read_hidden_dims(
        self,
        ws: Worksheet,
        max_row: int,
        col_letters: list[str],
    ) -> tuple[list[RawRowDimension], list[RawColumnDimension]]:
        """Return hidden-row and hidden-column dimension objects."""
        if not self._scan_hidden:
            return [], []

        hidden_rows: list[RawRowDimension] = []
        for row_idx, dim in ws.row_dimensions.items():
            if dim.hidden:
                hidden_rows.append(
                    RawRowDimension(
                        row_index=row_idx,
                        hidden=True,
                        height=dim.height,
                    )
                )

        hidden_cols: list[RawColumnDimension] = []
        for letter, dim in ws.column_dimensions.items():
            if dim.hidden:
                hidden_cols.append(
                    RawColumnDimension(
                        letter=letter,
                        hidden=True,
                        width=dim.width,
                    )
                )

        return hidden_rows, hidden_cols
