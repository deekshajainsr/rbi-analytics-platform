#!/usr/bin/env python3
"""
build_master_dataset.py
=======================
CLI entry-point for the RBI ATM/POS/Card Master Dataset Builder.

Usage
-----
Run from the project root (``rbi-analytics/``):

    python scripts/build_master_dataset.py

Optional arguments:

    --cleaned-dir     PATH   Cleaned Parquet input   (default: data/cleaned)
    --output-dir      PATH   Master dataset output   (default: data/master)
    --crosswalk-csv   PATH   Bank merger crosswalk   (default: config/bank_crosswalk.csv)
    --categories-csv  PATH   Bank category mapping   (default: config/bank_categories.csv)
    --report-dir      PATH   Report output dir       (default: reports)
    --log-dir         PATH   Log directory           (default: logs)
    --log-level       LEVEL  Logging verbosity       (default: INFO)
    --no-coverage           Skip missing-month coverage check

Outputs
-------
data/master/master_bank_statistics.parquet
data/master/master_bank_statistics.csv
reports/master_dataset_report.json
logs/master_dataset.log
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from analytics.master_dataset import (
    MasterDatasetBuilder,
    MasterDatasetExporter,
    BuildResult,
    ExportResult,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_SCRIPT_VERSION = "1.0.0"
_LOG_FORMAT  = "%(asctime)s  %(levelname)-8s  [%(name)s]  %(message)s"
_LOG_DATEFMT = "%Y-%m-%d %H:%M:%S"


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

def setup_logging(log_dir: Path, level: str) -> logging.Logger:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path    = log_dir / "master_dataset.log"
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
    return logging.getLogger("build_master_dataset")


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="build_master_dataset",
        description="Build the analytics-ready RBI ATM/POS/Card master dataset.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--cleaned-dir",
        type=Path,
        default=_PROJECT_ROOT / "data" / "cleaned",
        metavar="PATH",
        help="Directory containing cleaned Parquet files.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=_PROJECT_ROOT / "data" / "master",
        metavar="PATH",
        help="Output directory for master dataset files.",
    )
    parser.add_argument(
        "--crosswalk-csv",
        type=Path,
        default=_PROJECT_ROOT / "config" / "bank_crosswalk.csv",
        metavar="PATH",
        help="Bank merger / name-change crosswalk CSV.",
    )
    parser.add_argument(
        "--categories-csv",
        type=Path,
        default=_PROJECT_ROOT / "config" / "bank_categories.csv",
        metavar="PATH",
        help="Bank category mapping CSV.",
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
    parser.add_argument(
        "--no-coverage",
        action="store_true",
        help="Skip the (verbose) missing-month coverage check.",
    )
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Report generation
# ---------------------------------------------------------------------------

def build_report(
    build_result: BuildResult,
    export_result: ExportResult,
) -> dict:
    ir = build_result.integrity

    # Truncate coverage_gaps to first 50 banks to keep report readable
    coverage_gap_sample = dict(
        list(ir.coverage_gaps.items())[:50]
    ) if ir.coverage_gaps else {}

    return {
        "report_metadata": {
            "version":          _SCRIPT_VERSION,
            "generated_at":     datetime.now(timezone.utc).isoformat(),
            "schema_version":   build_result.schema_version,
            "source_file_count": len(build_result.source_files),
            "source_files":     build_result.source_files,
        },
        "row_counts": {
            "total_rows":  build_result.total_rows,
            "bank_rows":   build_result.bank_rows,
            "other_rows":  build_result.total_rows - build_result.bank_rows,
        },
        "bank_counts": {
            "unique_banks":           build_result.unique_bank_count,
            "date_range_earliest":    build_result.date_range[0],
            "date_range_latest":      build_result.date_range[1],
        },
        "bank_category_counts": {
            "by_category_bank_count": build_result.categories.category_bank_counts,
            "by_category_row_count":  build_result.categories.category_row_counts,
            "unknown_count":          build_result.categories.banks_unknown,
            "unknown_banks":          build_result.categories.unknown_bank_names,
        },
        "merger_crosswalk": {
            "crosswalk_entries":     build_result.merger.crosswalk_entries,
            "unique_banks_mapped":   build_result.merger.unique_banks_mapped,
            "rows_mapped":           build_result.merger.rows_mapped,
            "mapped_name_pairs":     build_result.merger.mapped_names,
        },
        "duplicate_check": {
            "passed":          ir.duplicate_check_passed,
            "duplicate_count": ir.duplicate_count,
            "duplicates":      ir.duplicate_details[:20],  # first 20
        },
        "missing_months": {
            "coverage_check_run":      ir.coverage_check_run,
            "expected_bank_months":    ir.total_bank_months_expected,
            "actual_bank_months":      ir.total_bank_months_actual,
            "banks_with_gaps":         ir.banks_with_gaps,
            "coverage_gap_sample":     coverage_gap_sample,
        },
        "export": {
            "parquet_path":       str(export_result.parquet_path),
            "csv_path":           str(export_result.csv_path),
            "rows_exported":      export_result.rows_exported,
            "columns_exported":   export_result.columns_exported,
            "parquet_size_bytes": export_result.parquet_size_bytes,
            "csv_size_bytes":     export_result.csv_size_bytes,
        },
    }


# ---------------------------------------------------------------------------
# Summary printer
# ---------------------------------------------------------------------------

def print_summary(
    build_result: BuildResult,
    export_result: ExportResult,
    log: logging.Logger,
) -> None:
    ir = build_result.integrity
    cr = build_result.categories
    mr = build_result.merger

    log.info("=" * 70)
    log.info("MASTER DATASET SUMMARY")
    log.info("  Source files      : %d", len(build_result.source_files))
    log.info("  Total rows        : %d", build_result.total_rows)
    log.info("  Bank rows         : %d", build_result.bank_rows)
    log.info("  Unique banks      : %d", build_result.unique_bank_count)
    log.info("  Date range        : %s -> %s", *build_result.date_range)
    log.info("")

    log.info("  Bank categories (unique banks per category):")
    for cat, cnt in sorted(cr.category_bank_counts.items()):
        log.info("    %-25s  %d bank(s)", cat, cnt)
    if cr.banks_unknown > 0:
        log.warning("    Unknown                    %d bank(s): %s",
                    cr.banks_unknown, cr.unknown_bank_names)
    log.info("")

    log.info("  Merger crosswalk  : %d entries  |  %d banks mapped  |  %d rows updated",
             mr.crosswalk_entries, mr.unique_banks_mapped, mr.rows_mapped)
    log.info("")

    dup_status = "PASSED" if ir.duplicate_check_passed else f"FAILED ({ir.duplicate_count} duplicates)"
    log.info("  Duplicate check   : %s", dup_status)

    if ir.coverage_check_run:
        log.info(
            "  Coverage check    : %d bank-months expected  |  %d actual  |  %d bank(s) with gaps",
            ir.total_bank_months_expected,
            ir.total_bank_months_actual,
            ir.banks_with_gaps,
        )
    log.info("")

    log.info("  Parquet : %s  (%.1f KB)",
             export_result.parquet_path, export_result.parquet_size_bytes / 1024)
    log.info("  CSV     : %s  (%.1f KB)",
             export_result.csv_path, export_result.csv_size_bytes / 1024)
    log.info("=" * 70)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    args = parse_args()
    log  = setup_logging(args.log_dir, args.log_level)

    log.info("=" * 70)
    log.info("RBI Master Dataset Builder  |  v%s", _SCRIPT_VERSION)
    log.info("  Cleaned dir    : %s", args.cleaned_dir)
    log.info("  Output dir     : %s", args.output_dir)
    log.info("  Crosswalk CSV  : %s", args.crosswalk_csv)
    log.info("  Categories CSV : %s", args.categories_csv)
    log.info("  Report dir     : %s", args.report_dir)
    log.info("=" * 70)

    # ── Step 1: Validate inputs ────────────────────────────────────────
    for path, name in [
        (args.cleaned_dir,    "cleaned-dir"),
        (args.crosswalk_csv,  "crosswalk-csv"),
        (args.categories_csv, "categories-csv"),
    ]:
        if not path.exists():
            log.error("Required path not found: %s (%s)", path, name)
            return 1

    # ── Step 2: Build master DataFrame ────────────────────────────────
    log.info("Building master dataset...")
    builder = MasterDatasetBuilder(
        crosswalk_csv=args.crosswalk_csv,
        categories_csv=args.categories_csv,
        check_coverage=not args.no_coverage,
    )
    master_df, build_result = builder.build(args.cleaned_dir)

    # ── Step 3: Export ─────────────────────────────────────────────────
    log.info("Exporting master dataset...")
    exporter = MasterDatasetExporter(output_dir=args.output_dir)
    export_result = exporter.export(master_df, label="master")

    # ── Step 4: Write report ──────────────────────────────────────────
    log.info("Writing master_dataset_report.json...")
    args.report_dir.mkdir(parents=True, exist_ok=True)
    report      = build_report(build_result, export_result)
    report_path = args.report_dir / "master_dataset_report.json"
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    log.info("  Written: %s", report_path)

    # ── Step 5: Summary ───────────────────────────────────────────────
    print_summary(build_result, export_result, log)
    log.info("Master dataset log: %s", args.log_dir / "master_dataset.log")

    # Return non-zero if integrity failed or unknown banks found
    if not build_result.integrity.duplicate_check_passed:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
