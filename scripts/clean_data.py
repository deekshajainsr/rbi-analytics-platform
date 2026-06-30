#!/usr/bin/env python3
"""
clean_data.py
=============
CLI entry-point for the RBI ATM/POS/Card Data Cleaning & Normalization pipeline.

Usage
-----
Run from the project root (``rbi-analytics/``):

    python scripts/clean_data.py

Optional arguments:

    --schema-report PATH    Inspection report         (default: reports/schema_report.json)
    --data-dir      PATH    Raw data directory        (default: data/raw)
    --yaml-path     PATH    Schema mapping config     (default: config/schema_mapping.yaml)
    --units-yaml    PATH    Unit normalization config (default: config/units.yaml)
    --aliases-csv   PATH    Bank name alias CSV       (default: config/bank_name_aliases.csv)
    --output-dir    PATH    Cleaned Parquet output    (default: data/cleaned)
    --report-dir    PATH    Report output directory   (default: reports)
    --log-dir       PATH    Log directory             (default: logs)
    --log-level     LEVEL   Logging verbosity         (default: INFO)

Outputs
-------
data/cleaned/{manifest_key}.parquet
    One Parquet file per workbook — 39-column cleaned schema.

reports/cleaning_report.json
    Full cleaning audit: per-workbook stats, warnings, row counts.

logs/cleaning.log
    Timestamped log of the entire run.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

# ── Ensure project root is on sys.path when script is run directly ────────
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import polars as pl

from analytics.cleaning import (
    CleaningPipeline,
    CleaningResult,
    CLEANED_COLUMN_NAMES,
)
from analytics.standardization import (
    SchemaDetector,
    SchemaMapper,
    WorkbookTransformer,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_SCRIPT_VERSION = "1.0.0"
_LOG_FORMAT  = "%(asctime)s  %(levelname)-8s  [%(name)s]  %(message)s"
_LOG_DATEFMT = "%Y-%m-%d %H:%M:%S"


# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------

def setup_logging(log_dir: Path, level: str) -> logging.Logger:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path    = log_dir / "cleaning.log"
    numeric_lvl = getattr(logging, level.upper(), logging.INFO)

    root = logging.getLogger()
    root.setLevel(numeric_lvl)
    root.handlers.clear()

    fh = logging.FileHandler(log_path, encoding="utf-8", mode="w")
    fh.setLevel(numeric_lvl)
    fh.setFormatter(logging.Formatter(_LOG_FORMAT, _LOG_DATEFMT))

    sh = logging.StreamHandler(sys.stdout)
    sh.setLevel(numeric_lvl)
    sh.setFormatter(logging.Formatter(_LOG_FORMAT, _LOG_DATEFMT))

    root.addHandler(fh)
    root.addHandler(sh)
    return logging.getLogger("clean_data")


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="clean_data",
        description="Clean and normalise RBI ATM/POS/Card workbook data.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--schema-report",
        type=Path,
        default=_PROJECT_ROOT / "reports" / "schema_report.json",
        metavar="PATH",
        help="Inspection report produced by inspect_dataset.py.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=_PROJECT_ROOT / "data" / "raw",
        metavar="PATH",
        help="Directory containing raw .XLSX workbooks.",
    )
    parser.add_argument(
        "--yaml-path",
        type=Path,
        default=_PROJECT_ROOT / "config" / "schema_mapping.yaml",
        metavar="PATH",
        help="Schema mapping YAML produced by standardize_schema.py.",
    )
    parser.add_argument(
        "--units-yaml",
        type=Path,
        default=_PROJECT_ROOT / "config" / "units.yaml",
        metavar="PATH",
        help="Unit normalization config.",
    )
    parser.add_argument(
        "--aliases-csv",
        type=Path,
        default=_PROJECT_ROOT / "config" / "bank_name_aliases.csv",
        metavar="PATH",
        help="Bank name alias CSV.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=_PROJECT_ROOT / "data" / "cleaned",
        metavar="PATH",
        help="Output directory for cleaned Parquet files.",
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
# Report generation
# ---------------------------------------------------------------------------

def build_cleaning_report(
    results: list[CleaningResult],
    output_dir: Path,
) -> dict:
    ok      = [r for r in results if r.status == "ok"]
    failed  = [r for r in results if r.status == "error"]

    pipeline_summary = {
        "total_null_replacements":       sum(r.value_clean.null_replacements    for r in ok),
        "total_whitespace_normalizations": sum(r.value_clean.whitespace_normalizations for r in ok),
        "total_type_conversion_nulls":   sum(r.conversion.conversion_nulls      for r in ok),
        "total_unit_normalization_rows": sum(r.normalization.rows_filled         for r in ok),
        "total_bank_name_aliases":       sum(r.bank_name_clean.aliases_applied  for r in ok),
        "total_trailing_dots_removed":   sum(r.bank_name_clean.trailing_dots_removed for r in ok),
        "total_validation_warnings":     sum(r.validation.warning_count         for r in ok),
    }

    workbook_details = []
    for r in sorted(results, key=lambda x: x.manifest_key):
        entry: dict = {
            "manifest_key":    r.manifest_key,
            "schema_id":       r.schema_id,
            "status":          r.status,
            "row_count":       r.row_count,
            "bank_row_count":  r.bank_row_count,
        }
        if r.status == "ok" and r.df is not None:
            entry["row_type_counts"]     = r.value_clean.row_type_counts
            entry["null_replacements"]   = r.value_clean.null_replacements
            entry["whitespace_normalizations"] = r.value_clean.whitespace_normalizations
            entry["type_conversion_nulls"]     = r.conversion.conversion_nulls
            entry["unit_normalization_rows"]   = r.normalization.rows_filled
            entry["bank_name_aliases_applied"] = r.bank_name_clean.aliases_applied
            entry["trailing_dots_removed"]     = r.bank_name_clean.trailing_dots_removed
            entry["validation_warnings"]       = r.validation.warnings
            entry["output_path"] = str(
                output_dir / f"{r.manifest_key}.parquet"
            )
        if r.error_message:
            entry["error_message"] = r.error_message
        workbook_details.append(entry)

    return {
        "report_metadata": {
            "version":             _SCRIPT_VERSION,
            "generated_at":        datetime.now(timezone.utc).isoformat(),
            "total_workbooks":     len(results),
            "successful":          len(ok),
            "failed":              len(failed),
            "cleaned_column_count": len(CLEANED_COLUMN_NAMES),
            "cleaned_columns":     list(CLEANED_COLUMN_NAMES),
        },
        "pipeline_summary":  pipeline_summary,
        "workbook_details":  workbook_details,
    }


# ---------------------------------------------------------------------------
# Summary printer
# ---------------------------------------------------------------------------

def print_summary(
    results: list[CleaningResult],
    log: logging.Logger,
) -> None:
    ok     = sum(1 for r in results if r.status == "ok")
    failed = sum(1 for r in results if r.status == "error")
    warn   = sum(r.validation.warning_count for r in results if r.status == "ok")

    by_schema: dict[str, int] = {}
    for r in results:
        by_schema[r.schema_id] = by_schema.get(r.schema_id, 0) + 1

    log.info("=" * 70)
    log.info("CLEANING SUMMARY")
    log.info("  %d workbooks processed", len(results))
    log.info("  %d ok   %d error(s)   %d validation warning(s)", ok, failed, warn)
    log.info("  Cleaned schema: %d columns", len(CLEANED_COLUMN_NAMES))
    log.info("")

    for schema_id in sorted(by_schema.keys()):
        log.info("    %-10s  %d file(s)", schema_id, by_schema[schema_id])

    if failed > 0:
        log.error("  Failures:")
        for r in results:
            if r.status == "error":
                log.error("    %s: %s", r.manifest_key, r.error_message)

    if warn > 0:
        log.warning("  Validation warnings:")
        for r in results:
            if r.status == "ok" and r.validation.warnings:
                for w in r.validation.warnings:
                    log.warning("    %s: %s", r.manifest_key, w)

    log.info("=" * 70)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    args = parse_args()
    log  = setup_logging(args.log_dir, args.log_level)

    log.info("=" * 70)
    log.info("RBI Data Cleaning  |  v%s", _SCRIPT_VERSION)
    log.info("  Schema report : %s", args.schema_report)
    log.info("  Data dir      : %s", args.data_dir)
    log.info("  YAML path     : %s", args.yaml_path)
    log.info("  Units YAML    : %s", args.units_yaml)
    log.info("  Aliases CSV   : %s", args.aliases_csv)
    log.info("  Output dir    : %s", args.output_dir)
    log.info("  Report dir    : %s", args.report_dir)
    log.info("=" * 70)

    # ── Step 1: Load schema detection report ──────────────────────────
    log.info("Step 1: Loading schema detection report...")
    detector = SchemaDetector.from_report(args.schema_report)
    log.info(
        "  Loaded %d workbooks across %d schema(s): %s",
        len(detector.workbooks),
        len(detector.schema_ids()),
        detector.schema_ids(),
    )

    # ── Step 2: Load schema mapper ────────────────────────────────────
    log.info("Step 2: Loading schema_mapping.yaml...")
    if not args.yaml_path.exists():
        log.error("  schema_mapping.yaml not found: %s", args.yaml_path)
        log.error("  Run standardize_schema.py first.")
        return 1
    mapper = SchemaMapper.from_yaml(args.yaml_path)
    log.info("  Loaded %d schema mapping(s)", len(mapper.schema_ids()))

    # ── Step 3: Transform raw workbooks to canonical DataFrames ───────
    log.info("Step 3: Transforming %d workbooks to canonical schema...", len(detector.workbooks))
    transformer = WorkbookTransformer(mapper=mapper, data_dir=args.data_dir)
    infos = sorted(detector.workbooks.values(), key=lambda w: (w.year, w.month))
    transform_results = transformer.transform_all(infos)

    ok_transforms = sum(1 for r in transform_results if r.status == "ok")
    err_transforms = sum(1 for r in transform_results if r.status == "error")
    log.info("  Transform: %d ok, %d error(s)", ok_transforms, err_transforms)

    if err_transforms > 0:
        for tr in transform_results:
            if tr.status == "error":
                log.error("  Transform failed: %s — %s", tr.manifest_key, tr.error_message)
        log.error("  Aborting: fix transform errors before cleaning.")
        return 1

    # Build workbook dict: manifest_key → (df, schema_id)
    workbooks: dict[str, tuple[pl.DataFrame, str]] = {
        tr.manifest_key: (tr.df, tr.schema_id)
        for tr in transform_results
        if tr.df is not None
    }

    # ── Step 4: Run cleaning pipeline ─────────────────────────────────
    log.info("Step 4: Running cleaning pipeline on %d workbooks...", len(workbooks))
    pipeline = CleaningPipeline(
        units_yaml=args.units_yaml,
        aliases_csv=args.aliases_csv,
    )
    results = pipeline.clean_all(workbooks)

    ok_count    = sum(1 for r in results if r.status == "ok")
    error_count = sum(1 for r in results if r.status == "error")
    log.info("  Cleaned: %d ok, %d error(s)", ok_count, error_count)

    # ── Step 5: Save cleaned DataFrames as Parquet ────────────────────
    log.info("Step 5: Writing cleaned Parquet files to %s ...", args.output_dir)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    saved = 0
    for r in results:
        if r.status == "ok" and r.df is not None:
            out_path = args.output_dir / f"{r.manifest_key}.parquet"
            r.df.write_parquet(str(out_path))
            saved += 1
    log.info("  Saved %d Parquet file(s)", saved)

    # ── Step 6: Write cleaning report ─────────────────────────────────
    log.info("Step 6: Writing cleaning_report.json...")
    args.report_dir.mkdir(parents=True, exist_ok=True)
    report      = build_cleaning_report(results, args.output_dir)
    report_path = args.report_dir / "cleaning_report.json"
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    log.info("  Written: %s", report_path)

    # ── Step 7: Summary ───────────────────────────────────────────────
    print_summary(results, log)
    log.info("Cleaning log: %s", args.log_dir / "cleaning.log")

    return 1 if error_count > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
