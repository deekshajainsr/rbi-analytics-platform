#!/usr/bin/env python3
"""
standardize_schema.py
=====================
CLI entry-point for the RBI ATM/POS/Card Schema Standardization pipeline.

Usage
-----
Run from the project root (``rbi-analytics/``):

    python scripts/standardize_schema.py

Optional arguments:

    --schema-report PATH    Inspection report  (default: reports/schema_report.json)
    --data-dir      PATH    Raw data directory (default: data/raw)
    --yaml-path     PATH    Mapping config     (default: config/schema_mapping.yaml)
    --report-dir    PATH    Output directory   (default: reports)
    --log-dir       PATH    Log directory      (default: logs)
    --log-level     LEVEL   Logging verbosity  (default: INFO)
    --regen-yaml            Regenerate schema_mapping.yaml even if it already exists.

Outputs
-------
config/schema_mapping.yaml
    Auto-generated column-mapping config (edit to override mappings).

reports/schema_mapping_report.json
    Full mapping audit: per-workbook mapped/null/warning details.

logs/standardization.log
    Timestamped log of the entire run.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

# ── Ensure project root is on sys.path when script is run directly ────────
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from analytics.standardization import (
    CanonicalSchema,
    ReportGenerator,
    SchemaDetector,
    SchemaMapper,
    WorkbookTransformer,
)
from analytics.standardization.workbook_transformer import TransformResult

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
    log_path    = log_dir / "standardization.log"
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
    return logging.getLogger("standardize_schema")


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="standardize_schema",
        description="Standardize RBI ATM/POS/Card workbook schemas to a canonical form.",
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
        help="Column-mapping YAML config (created on first run; editable).",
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
        "--regen-yaml",
        action="store_true",
        help="Regenerate schema_mapping.yaml from built-in maps even if it already exists.",
    )
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Summary printer
# ---------------------------------------------------------------------------


def print_summary(
    results: list[TransformResult],
    log: logging.Logger,
    validation_errors: list[str],
) -> None:
    ok     = sum(1 for r in results if r.status == "ok")
    failed = sum(1 for r in results if r.status == "error")

    # Collect per-schema stats
    by_schema: dict[str, list[TransformResult]] = {}
    for r in results:
        by_schema.setdefault(r.schema_id, []).append(r)

    log.info("=" * 70)
    log.info("STANDARDIZATION SUMMARY")
    log.info("  %d workbooks processed", len(results))
    log.info("  %d schema variants mapped", len(by_schema))
    log.info("  %d mapping failures", failed)
    log.info(
        "  Canonical schema established: %d columns",
        len(CanonicalSchema().column_names),
    )
    log.info(
        "  Schema validation: %s",
        "PASSED" if not validation_errors else f"FAILED ({len(validation_errors)} error(s))",
    )
    log.info("")

    for sid in sorted(by_schema.keys()):
        group    = by_schema[sid]
        ok_group = [r for r in group if r.status == "ok" and r.null_columns is not None]
        null_count = len(ok_group[0].null_columns) if ok_group else 0
        mapped_count = len([m for m in ok_group[0].mapped_columns if m.mapped]) if ok_group else 0
        log.info(
            "    %-10s  %2d files  |  %2d cols mapped  |  %2d NULL cols added",
            sid, len(group), mapped_count, null_count,
        )

    if failed > 0:
        log.error("  Failures:")
        for r in results:
            if r.status == "error":
                log.error("    %s: %s", r.manifest_key, r.error_message)

    if validation_errors:
        log.error("  Validation errors:")
        for err in validation_errors:
            log.error("    %s", err)

    log.info("=" * 70)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    args = parse_args()
    log  = setup_logging(args.log_dir, args.log_level)

    log.info("=" * 70)
    log.info("RBI Schema Standardization  |  v%s", _SCRIPT_VERSION)
    log.info("  Schema report : %s", args.schema_report)
    log.info("  Data dir      : %s", args.data_dir)
    log.info("  YAML path     : %s", args.yaml_path)
    log.info("  Report dir    : %s", args.report_dir)
    log.info("=" * 70)

    # ── Step 1: Parse inspection report ───────────────────────────────
    log.info("Step 1: Loading schema detection report...")
    detector = SchemaDetector.from_report(args.schema_report)
    log.info(
        "  Loaded %d workbooks across %d schema variant(s): %s",
        len(detector.workbooks),
        len(detector.schema_ids()),
        detector.schema_ids(),
    )

    # ── Step 2: Build or load schema mapper ───────────────────────────
    if not args.yaml_path.exists() or args.regen_yaml:
        action = "Regenerating" if args.yaml_path.exists() else "Generating"
        log.info("Step 2: %s schema_mapping.yaml from built-in maps...", action)
        mapper = SchemaMapper.from_builtin()
        mapper.save_yaml(args.yaml_path, detector)
        log.info("  Written: %s", args.yaml_path)
    else:
        log.info("Step 2: Loading schema_mapping.yaml (source of truth)...")
        mapper = SchemaMapper.from_yaml(args.yaml_path)
        log.info("  Loaded %d schema mapping(s)", len(mapper.schema_ids()))

    # ── Step 3: Transform all workbooks ───────────────────────────────
    log.info("Step 3: Transforming %d workbooks...", len(detector.workbooks))
    transformer = WorkbookTransformer(mapper=mapper, data_dir=args.data_dir)
    infos       = sorted(
        detector.workbooks.values(), key=lambda w: (w.year, w.month)
    )
    results = transformer.transform_all(infos)

    ok_count     = sum(1 for r in results if r.status == "ok")
    error_count  = sum(1 for r in results if r.status == "error")
    log.info("  Transformed: %d ok, %d error(s)", ok_count, error_count)

    # ── Step 4: Validate canonical schema consistency ─────────────────
    log.info("Step 4: Validating canonical schema consistency...")
    canonical_schema     = CanonicalSchema()
    validation_errors: list[str] = []

    for r in results:
        if r.df is not None:
            errs = canonical_schema.validate(r.df, label=r.manifest_key)
            validation_errors.extend(errs)

    if validation_errors:
        for err in validation_errors:
            log.error("  VALIDATION ERROR: %s", err)
        log.error("  Validation FAILED — %d violation(s)", len(validation_errors))
    else:
        log.info(
            "  All %d DataFrames conform to the canonical schema", ok_count
        )

    # ── Step 5: Generate mapping report ───────────────────────────────
    log.info("Step 5: Writing schema_mapping_report.json...")
    reporter    = ReportGenerator()
    report_path = reporter.generate(results, args.report_dir)
    log.info("  Written: %s", report_path)

    # ── Step 6: Summary ───────────────────────────────────────────────
    print_summary(results, log, validation_errors)
    log.info("Standardization log: %s", args.log_dir / "standardization.log")

    # Fail if any workbook errored or validation failed
    if error_count > 0 or validation_errors:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
