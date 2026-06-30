#!/usr/bin/env python3
"""
validate_pipeline.py
====================
CLI entry-point for the RBI Analytics Validation module.

Verifies every analytical output against the master dataset.
All operations are READ-ONLY — no datasets are modified.

Usage
-----
Run from the project root (``rbi-analytics/``):

    python scripts/validate_pipeline.py

Optional arguments:

    --master-file     PATH   Master Parquet             (default: data/master/master_bank_statistics.parquet)
    --analytics-dir   PATH   Analytics outputs dir      (default: data/analytics)
    --report-dir      PATH   Report output dir          (default: reports)
    --log-dir         PATH   Log directory              (default: logs)
    --log-level       LEVEL  Logging verbosity          (default: INFO)
    --skip            LIST   Comma-separated validators to skip
                             (integrity,kpi,market_share,growth,rankings,productivity)

Outputs
-------
reports/validation_report.json

Exit codes
----------
0  — All CRITICAL checks passed (pipeline PASS)
1  — One or more CRITICAL checks failed (pipeline FAIL)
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

from analytics.validation import (
    IntegrityValidator,
    KPIValidator,
    MarketShareValidator,
    GrowthValidator,
    RankingsValidator,
    ProductivityValidator,
    ValidatorResult,
    CRITICAL,
)

_SCRIPT_VERSION = "1.0.0"
_LOG_FORMAT  = "%(asctime)s  %(levelname)-8s  [%(name)s]  %(message)s"
_LOG_DATEFMT = "%Y-%m-%d %H:%M:%S"

# Ordered list of (name, factory)
_ALL_VALIDATORS = [
    "integrity",
    "kpi",
    "market_share",
    "growth",
    "rankings",
    "productivity",
]


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

def setup_logging(log_dir: Path, level: str) -> logging.Logger:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path    = log_dir / "validation.log"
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
    return logging.getLogger("validate_pipeline")


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="validate_pipeline",
        description="Read-only validation of RBI analytics pipeline outputs.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--master-file",
        type=Path,
        default=_PROJECT_ROOT / "data" / "master" / "master_bank_statistics.parquet",
        metavar="PATH",
    )
    parser.add_argument(
        "--analytics-dir",
        type=Path,
        default=_PROJECT_ROOT / "data" / "analytics",
        metavar="PATH",
    )
    parser.add_argument(
        "--report-dir",
        type=Path,
        default=_PROJECT_ROOT / "reports",
        metavar="PATH",
    )
    parser.add_argument(
        "--log-dir",
        type=Path,
        default=_PROJECT_ROOT / "logs",
        metavar="PATH",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
    )
    parser.add_argument(
        "--skip",
        default="",
        metavar="LIST",
        help="Comma-separated list of validators to skip.",
    )
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Validator runner
# ---------------------------------------------------------------------------

def run_validators(
    master_path: Path,
    analytics_dir: Path,
    skip: set[str],
    log: logging.Logger,
) -> list[ValidatorResult]:
    results: list[ValidatorResult] = []

    def _run(name: str, validator):
        if name in skip:
            log.info("--- %s: SKIPPED ---", name.upper())
            return
        log.info("--- %s ---", name.upper())
        r = validator.validate()
        results.append(r)
        status = "PASS" if r.passed else "FAIL"
        log.info(
            "%s: %s  (%d/%d checks passed, %d critical failures)",
            name.upper(), status, r.passed_count, r.total_checks, r.failed_critical_count,
        )
        for c in r.critical_failures:
            log.error("  [CRITICAL FAIL] %s: %s", c.name, c.message)
        for c in r.warning_failures:
            log.warning("  [WARNING] %s: %s", c.name, c.message)

    _run("integrity",    IntegrityValidator(master_path))
    _run("kpi",          KPIValidator(master_path, analytics_dir))
    _run("market_share", MarketShareValidator(analytics_dir))
    _run("growth",       GrowthValidator(master_path, analytics_dir))
    _run("rankings",     RankingsValidator(master_path, analytics_dir))
    _run("productivity", ProductivityValidator(master_path, analytics_dir))

    return results


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

def build_report(
    args: argparse.Namespace,
    results: list[ValidatorResult],
    skipped: list[str],
) -> dict:
    total_checks   = sum(r.total_checks   for r in results)
    total_passed   = sum(r.passed_count   for r in results)
    total_failed_c = sum(r.failed_critical_count for r in results)
    total_failed_w = sum(len(r.warning_failures) for r in results)
    overall_pass   = all(r.passed for r in results)

    return {
        "report_metadata": {
            "version":        _SCRIPT_VERSION,
            "generated_at":   datetime.now(timezone.utc).isoformat(),
            "master_file":    str(args.master_file),
            "analytics_dir":  str(args.analytics_dir),
            "skipped":        skipped,
        },
        "summary": {
            "overall_result":    "PASS" if overall_pass else "FAIL",
            "total_checks":      total_checks,
            "passed":            total_passed,
            "failed_critical":   total_failed_c,
            "warnings":          total_failed_w,
        },
        "validators": {r.validator_name: r.to_dict() for r in results},
    }


# ---------------------------------------------------------------------------
# Summary printer
# ---------------------------------------------------------------------------

def print_summary(
    results: list[ValidatorResult],
    log: logging.Logger,
) -> None:
    total_checks = sum(r.total_checks for r in results)
    total_passed = sum(r.passed_count for r in results)
    total_failed = sum(r.failed_critical_count for r in results)
    overall_pass = all(r.passed for r in results)

    log.info("=" * 70)
    log.info("VALIDATION SUMMARY")
    log.info("")

    col_w = 18
    for r in results:
        status = "PASS" if r.passed else "FAIL"
        log.info(
            "  %-18s  %s  (%d/%d checks, %d critical failures)",
            r.validator_name, status, r.passed_count, r.total_checks, r.failed_critical_count,
        )

    log.info("")
    log.info("  Total checks : %d", total_checks)
    log.info("  Passed       : %d", total_passed)
    log.info("  Failed (crit): %d", total_failed)
    log.info("")

    if overall_pass:
        log.info("  RESULT: ** PASS **  All critical checks passed.")
    else:
        log.error("  RESULT: ** FAIL **  %d critical check(s) failed.", total_failed)
        log.error("")
        for r in results:
            for c in r.critical_failures:
                log.error("    [%s] %s: %s", r.validator_name.upper(), c.name, c.message)

    log.info("=" * 70)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    args = parse_args()
    log  = setup_logging(args.log_dir, args.log_level)

    log.info("=" * 70)
    log.info("RBI Analytics Validator  |  v%s  (READ-ONLY)", _SCRIPT_VERSION)
    log.info("  Master file   : %s", args.master_file)
    log.info("  Analytics dir : %s", args.analytics_dir)
    log.info("=" * 70)

    # Validate paths
    if not args.master_file.exists():
        log.error("Master file not found: %s", args.master_file)
        return 1
    if not args.analytics_dir.exists():
        log.error("Analytics dir not found: %s", args.analytics_dir)
        return 1

    skip_set = {s.strip() for s in args.skip.split(",") if s.strip()}
    if skip_set:
        log.info("Skipping validators: %s", sorted(skip_set))

    # Run all validators
    results = run_validators(args.master_file, args.analytics_dir, skip_set, log)

    # Write report
    log.info("Writing validation_report.json...")
    args.report_dir.mkdir(parents=True, exist_ok=True)
    skipped_list = sorted(skip_set)
    report       = build_report(args, results, skipped_list)
    report_path  = args.report_dir / "validation_report.json"
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    log.info("  Written: %s", report_path)

    # Print summary
    print_summary(results, log)
    log.info("Validation log: %s", args.log_dir / "validation.log")

    overall_pass = all(r.passed for r in results)
    return 0 if overall_pass else 1


if __name__ == "__main__":
    sys.exit(main())
