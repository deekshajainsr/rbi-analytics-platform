#!/usr/bin/env python3
"""
inspect_dataset.py
==================
Entry-point script for the RBI ATM/POS/Card dataset inspection pipeline.

Usage
-----
Run from the project root (``rbi-analytics/``):

    python scripts/inspect_dataset.py

Optional arguments:

    --data-dir      PATH     Raw data directory  (default: data/raw)
    --manifest      PATH     Download manifest   (default: download_manifest.json)
    --report-dir    PATH     Output directory    (default: reports)
    --log-dir       PATH     Log directory       (default: logs)
    --log-level     LEVEL    Logging level       (default: INFO)

Outputs
-------
reports/schema_report.json
    Full inspection metadata tree.

reports/file_inventory.csv
    Summary table — one row per workbook.

logs/inspection.log
    Timestamped log of the entire run.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

# ── Ensure project root is on sys.path when script is run directly ────────
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from analytics.inspection import DatasetInspector, _serialise
from analytics.inspection.models import (
    DatasetInspectionResult,
    InspectionStatus,
    WorkbookInspectionResult,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_SCRIPT_VERSION = "1.0.0"
_LOG_FORMAT = "%(asctime)s  %(levelname)-8s  [%(name)s]  %(message)s"
_LOG_DATEFMT = "%Y-%m-%d %H:%M:%S"

_CSV_FIELDNAMES = [
    "Filename",
    "Month",
    "Year",
    "Sheet_Count",
    "Primary_Sheet",
    "Rows",
    "Columns",
    "Header_Row",
    "Data_Start_Row",
    "Merged_Cells",
    "Detected_Schema",
    "Status",
    "Warnings",
]

# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------


def setup_logging(log_dir: Path, level: str) -> logging.Logger:
    """
    Configure root logger with a file handler (``logs/inspection.log``)
    and a stream handler (stdout).

    Returns the root logger after configuration.
    """
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "inspection.log"

    numeric_level = getattr(logging, level.upper(), logging.INFO)

    root = logging.getLogger()
    root.setLevel(numeric_level)

    # Remove any handlers added by a previous call (idempotent)
    root.handlers.clear()

    file_handler = logging.FileHandler(log_path, encoding="utf-8", mode="w")
    file_handler.setLevel(numeric_level)
    file_handler.setFormatter(logging.Formatter(_LOG_FORMAT, _LOG_DATEFMT))

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setLevel(numeric_level)
    stream_handler.setFormatter(logging.Formatter(_LOG_FORMAT, _LOG_DATEFMT))

    root.addHandler(file_handler)
    root.addHandler(stream_handler)

    return logging.getLogger("inspect_dataset")


# ---------------------------------------------------------------------------
# CLI argument parsing
# ---------------------------------------------------------------------------


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="inspect_dataset",
        description="Inspect RBI ATM/POS/Card Statistics monthly Excel files.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=_PROJECT_ROOT / "data" / "raw",
        metavar="PATH",
        help="Directory containing raw .XLSX workbooks.",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=_PROJECT_ROOT / "download_manifest.json",
        metavar="PATH",
        help="Download manifest JSON (maps filenames to month/year).",
    )
    parser.add_argument(
        "--report-dir",
        type=Path,
        default=_PROJECT_ROOT / "reports",
        metavar="PATH",
        help="Directory for output reports.",
    )
    parser.add_argument(
        "--log-dir",
        type=Path,
        default=_PROJECT_ROOT / "logs",
        metavar="PATH",
        help="Directory for log files.",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging verbosity.",
    )
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Report writers
# ---------------------------------------------------------------------------


def write_schema_report(result: DatasetInspectionResult, report_dir: Path) -> Path:
    """
    Serialise the full inspection result to ``reports/schema_report.json``.

    The JSON structure is:
    ::

        {
          "inspection_metadata": { ... },
          "dataset_warnings":    [ ... ],
          "schemas":             { "Schema_A": { ... }, ... },
          "workbooks":           { "Jan2022": { ... }, ... }
        }

    Returns the output path.
    """
    report_dir.mkdir(parents=True, exist_ok=True)
    out_path = report_dir / "schema_report.json"

    # Build a structured dict rather than serialising the raw dataclass tree
    # so that the JSON is human-navigable.
    schemas_section: dict = {}
    for schema in result.schemas:
        schemas_section[schema.schema_id] = {
            "schema_id":         schema.schema_id,
            "fingerprint":       schema.fingerprint,
            "column_count":      schema.column_count,
            "raw_column_names":  _serialise(schema.raw_column_names),
            "file_count":        schema.file_count,
            "file_keys":         schema.file_keys,
        }

    workbooks_section: dict = {}
    for wb in result.workbooks:
        primary_sheet = None
        if wb.primary_sheet_index is not None and wb.sheets:
            ps = wb.sheets[wb.primary_sheet_index]
            primary_sheet = {
                "name":                  ps.name,
                "state":                 ps.state,
                "is_hidden":             ps.is_hidden,
                "is_completely_empty":   ps.is_completely_empty,
                "max_row":               ps.max_row,
                "max_col":               ps.max_col,
                "header_row_index":      ps.header_row_index,
                "header_block_rows":     list(ps.header_block_rows),
                "data_start_row":        ps.data_start_row,
                "column_names":          _serialise(ps.column_names),
                "duplicate_column_names":list(ps.duplicate_column_names),
                "empty_row_count":       len(ps.empty_row_indices),
                "empty_column_letters":  list(ps.empty_column_letters),
                "hidden_row_indices":    list(ps.hidden_row_indices),
                "hidden_column_letters": list(ps.hidden_column_letters),
                "merged_cell_count":     len(ps.merged_cells),
                "merged_cells":          [
                    {"range": m.range_string, "rows": [m.min_row, m.max_row],
                     "cols": [m.min_col, m.max_col]}
                    for m in ps.merged_cells
                ],
                "columns": [
                    {
                        "index":              col.index,
                        "letter":             col.letter,
                        "raw_name":           _serialise(col.raw_name),
                        "data_type":          col.data_type.value,
                        "total_data_rows":    col.total_data_rows,
                        "non_empty_count":    col.non_empty_count,
                        "null_count":         col.null_count,
                        "is_entirely_empty":  col.is_entirely_empty,
                        "is_duplicate_name":  col.is_duplicate_name,
                        "unique_value_count": col.unique_value_count,
                        "sample_values":      _serialise(col.sample_values),
                    }
                    for col in ps.columns
                ],
                "warnings": [
                    {"code": w.code, "severity": w.severity.value, "message": w.message}
                    for w in ps.warnings
                ],
            }

        all_sheets = []
        for s in wb.sheets:
            all_sheets.append({
                "name":                s.name,
                "index":               s.index,
                "state":               s.state,
                "is_hidden":           s.is_hidden,
                "is_active":           s.is_active,
                "is_completely_empty": s.is_completely_empty,
                "max_row":             s.max_row,
                "max_col":             s.max_col,
                "header_row_index":    s.header_row_index,
                "data_start_row":      s.data_start_row,
                "merged_cell_count":   len(s.merged_cells),
            })

        workbooks_section[wb.manifest_key] = {
            "manifest_key":   wb.manifest_key,
            "month":          wb.month,
            "year":           wb.year,
            "schema_id":      wb.schema_id,
            "status":         wb.status.value,
            "error_message":  wb.error_message,
            "file_info": {
                "filename":        wb.file_info.filename,
                "file_size_bytes": wb.file_info.file_size_bytes,
                "created_at":      _serialise(wb.file_info.created_at),
                "modified_at":     _serialise(wb.file_info.modified_at),
            },
            "sheet_count":    wb.sheet_count,
            "sheet_names":    list(wb.sheet_names),
            "sheets_summary": all_sheets,
            "primary_sheet":  primary_sheet,
            "workbook_warnings": [
                {"code": w.code, "severity": w.severity.value, "message": w.message}
                for w in wb.warnings
            ],
        }

    report: dict = {
        "inspection_metadata": {
            "generated_at":       result.generated_at.isoformat(),
            "inspector_version":  result.inspector_version,
            "script_version":     _SCRIPT_VERSION,
            "data_directory":     str(result.data_directory),
            "total_files":        result.total_files,
            "successful":         result.successful,
            "failed":             result.failed,
            "schema_count":       result.schema_count,
        },
        "dataset_warnings": [
            {
                "code":     w.code,
                "severity": w.severity.value,
                "message":  w.message,
                "location": w.location,
            }
            for w in result.dataset_warnings
        ],
        "schemas":   schemas_section,
        "workbooks": workbooks_section,
    }

    out_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    return out_path


def write_file_inventory(result: DatasetInspectionResult, report_dir: Path) -> Path:
    """
    Write ``reports/file_inventory.csv`` — one row per workbook.

    Returns the output path.
    """
    report_dir.mkdir(parents=True, exist_ok=True)
    out_path = report_dir / "file_inventory.csv"

    # Month name lookup
    _MONTHS = ["", "January", "February", "March", "April", "May", "June",
               "July", "August", "September", "October", "November", "December"]

    rows: list[dict] = []
    for wb in result.workbooks:
        # Aggregate all sheet-level warnings
        all_warnings: list[str] = [w.message for w in wb.warnings]
        primary_sheet_name = ""
        primary_rows = ""
        primary_cols = ""
        primary_header_row = ""
        primary_data_start = ""
        primary_merged = ""

        if wb.primary_sheet_index is not None and wb.sheets:
            ps = wb.sheets[wb.primary_sheet_index]
            primary_sheet_name = ps.name
            primary_rows       = str(ps.max_row)
            primary_cols       = str(ps.max_col)
            primary_header_row = str(ps.header_row_index) if ps.header_row_index else ""
            primary_data_start = str(ps.data_start_row) if ps.data_start_row else ""
            primary_merged     = str(len(ps.merged_cells))
            all_warnings.extend(w.message for w in ps.warnings)

        month_name = _MONTHS[wb.month] if 1 <= wb.month <= 12 else str(wb.month)
        warnings_str = "; ".join(all_warnings) if all_warnings else ""

        rows.append({
            "Filename":        wb.file_info.filename,
            "Month":           month_name,
            "Year":            str(wb.year),
            "Sheet_Count":     str(wb.sheet_count),
            "Primary_Sheet":   primary_sheet_name,
            "Rows":            primary_rows,
            "Columns":         primary_cols,
            "Header_Row":      primary_header_row,
            "Data_Start_Row":  primary_data_start,
            "Merged_Cells":    primary_merged,
            "Detected_Schema": wb.schema_id,
            "Status":          wb.status.value,
            "Warnings":        warnings_str,
        })

    with out_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=_CSV_FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)

    return out_path


# ---------------------------------------------------------------------------
# Summary printer
# ---------------------------------------------------------------------------


def print_summary(result: DatasetInspectionResult, log: logging.Logger) -> None:
    """Log a human-readable summary after the run completes."""
    log.info("=" * 70)
    log.info("INSPECTION SUMMARY")
    log.info("  Generated at     : %s", result.generated_at.strftime("%Y-%m-%d %H:%M:%S UTC"))
    log.info("  Total files      : %d", result.total_files)
    log.info("  Successful       : %d", result.successful)
    log.info("  Failed           : %d", result.failed)
    log.info("  Schemas detected : %d", result.schema_count)

    for schema in sorted(result.schemas, key=lambda s: s.schema_id):
        non_null_cols = [n for n in schema.raw_column_names if n is not None and n != ""]
        log.info(
            "    %-12s  %2d files  |  %d cols  |  top headers: %s",
            schema.schema_id,
            schema.file_count,
            schema.column_count,
            str(non_null_cols[:5])[1:-1],
        )

    if result.dataset_warnings:
        log.info("  Dataset warnings:")
        for w in result.dataset_warnings:
            log.warning("    [%s] %s", w.code, w.message)

    log.info("=" * 70)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    """
    Run the full inspection pipeline.

    Returns
    -------
    int
        Exit code: ``0`` on success, ``1`` if any workbook failed to read.
    """
    args = parse_args()
    log = setup_logging(args.log_dir, args.log_level)

    log.info("=" * 70)
    log.info("RBI Dataset Inspection  |  v%s", _SCRIPT_VERSION)
    log.info("  Data dir   : %s", args.data_dir)
    log.info("  Manifest   : %s", args.manifest)
    log.info("  Report dir : %s", args.report_dir)
    log.info("=" * 70)

    # ── Run inspection ─────────────────────────────────────────────────
    inspector = DatasetInspector(
        data_dir=args.data_dir,
        manifest_path=args.manifest,
    )

    result: DatasetInspectionResult = inspector.run()

    # ── Write reports ──────────────────────────────────────────────────
    json_path = write_schema_report(result, args.report_dir)
    log.info("Schema report written : %s", json_path)

    csv_path = write_file_inventory(result, args.report_dir)
    log.info("File inventory written: %s", csv_path)

    # ── Print summary ──────────────────────────────────────────────────
    print_summary(result, log)

    log.info("Inspection log        : %s", args.log_dir / "inspection.log")

    return 1 if result.failed > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
