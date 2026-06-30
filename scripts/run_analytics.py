#!/usr/bin/env python3
"""
run_analytics.py
================
CLI entry-point for the RBI Analytics Engine.

Usage
-----
Run from the project root (``rbi-analytics/``):

    python scripts/run_analytics.py

Optional arguments:

    --master-file     PATH   Master Parquet input   (default: data/master/master_bank_statistics.parquet)
    --output-dir      PATH   Analytics output dir   (default: data/analytics)
    --report-dir      PATH   Report output dir      (default: reports)
    --log-dir         PATH   Log directory          (default: logs)
    --log-level       LEVEL  Logging verbosity      (default: INFO)
    --category        NAME   Filter to one bank category (optional)
    --banks           NAME   Comma-separated bank names to filter (optional)
    --start-year      INT    Start year  (optional)
    --start-month     INT    Start month (optional, requires --start-year)
    --end-year        INT    End year    (optional)
    --end-month       INT    End month   (optional, requires --end-year)

Outputs
-------
data/analytics/kpi_summary.parquet
data/analytics/market_share.parquet
data/analytics/growth_metrics.parquet
data/analytics/productivity.parquet
data/analytics/rankings.parquet
data/analytics/trend_data.parquet
reports/analytics_report.json
logs/analytics.log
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

from analytics.metrics import (
    DataFilter,
    KPICalculator,
    MarketShareCalculator,
    GrowthCalculator,
    ProductivityCalculator,
    RankingsCalculator,
    TrendsCalculator,
    AnalyticsExporter,
    AnalyticsExportResult,
)

_SCRIPT_VERSION = "1.0.0"
_LOG_FORMAT  = "%(asctime)s  %(levelname)-8s  [%(name)s]  %(message)s"
_LOG_DATEFMT = "%Y-%m-%d %H:%M:%S"


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

def setup_logging(log_dir: Path, level: str) -> logging.Logger:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path    = log_dir / "analytics.log"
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
    return logging.getLogger("run_analytics")


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="run_analytics",
        description="Run the RBI analytics engine over the master dataset.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--master-file",
        type=Path,
        default=_PROJECT_ROOT / "data" / "master" / "master_bank_statistics.parquet",
        metavar="PATH",
    )
    parser.add_argument(
        "--output-dir",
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
        "--category",
        default=None,
        metavar="NAME",
        help="Filter to a single bank_category (e.g. 'Public Sector').",
    )
    parser.add_argument(
        "--banks",
        default=None,
        metavar="NAMES",
        help="Comma-separated standardized bank names to restrict analysis to.",
    )
    parser.add_argument("--start-year",  type=int, default=None)
    parser.add_argument("--start-month", type=int, default=None)
    parser.add_argument("--end-year",    type=int, default=None)
    parser.add_argument("--end-month",   type=int, default=None)
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Report builder
# ---------------------------------------------------------------------------

def build_report(
    args: argparse.Namespace,
    df_rows: int,
    df_banks: int,
    date_range: tuple[str, str],
    export_result: AnalyticsExportResult,
) -> dict:
    return {
        "report_metadata": {
            "version":      _SCRIPT_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "master_file":  str(args.master_file),
        },
        "filters_applied": {
            "category":    args.category,
            "banks":       args.banks,
            "start":       f"{args.start_year}-{args.start_month:02d}"
                           if args.start_year else None,
            "end":         f"{args.end_year}-{args.end_month:02d}"
                           if args.end_year else None,
        },
        "input_summary": {
            "bank_rows":    df_rows,
            "unique_banks": df_banks,
            "date_range":   {"earliest": date_range[0], "latest": date_range[1]},
        },
        "output_files": {
            fname: {
                "rows":       export_result.row_counts.get(fname, 0),
                "size_bytes": export_result.file_sizes.get(fname, 0),
                "path":       str(export_result.output_dir / fname),
            }
            for fname in export_result.files_written
        },
        "total_output_bytes": export_result.total_bytes,
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    args = parse_args()
    log  = setup_logging(args.log_dir, args.log_level)

    log.info("=" * 70)
    log.info("RBI Analytics Engine  |  v%s", _SCRIPT_VERSION)
    log.info("  Master file  : %s", args.master_file)
    log.info("  Output dir   : %s", args.output_dir)
    log.info("=" * 70)

    # ── Step 1: Validate input ─────────────────────────────────────────
    if not args.master_file.exists():
        log.error("Master file not found: %s", args.master_file)
        return 1

    # ── Step 2: Load and prepare ──────────────────────────────────────
    log.info("Loading master dataset...")
    df = DataFilter.load_and_prepare(args.master_file)
    log.info("Loaded: %d bank rows", len(df))

    # ── Step 3: Apply optional filters ───────────────────────────────
    if args.category:
        df = DataFilter.filter_category(df, [args.category])
        log.info("Filtered to category '%s': %d rows", args.category, len(df))

    if args.banks:
        bank_list = [b.strip() for b in args.banks.split(",")]
        df = DataFilter.filter_banks(df, bank_list)
        log.info("Filtered to %d bank(s): %d rows", len(bank_list), len(df))

    if args.start_year and args.start_month and args.end_year and args.end_month:
        df = DataFilter.filter_date_range(
            df,
            (args.start_year, args.start_month),
            (args.end_year,   args.end_month),
        )
        log.info("Date-filtered: %d rows", len(df))

    if len(df) == 0:
        log.error("No rows remain after filtering — nothing to compute.")
        return 1

    # Capture stats for the report
    df_rows  = len(df)
    df_banks = int(df["standardized_bank_name"].n_unique())
    min_row  = df.sort(["year", "month"]).row(0, named=True)
    max_row  = df.sort(["year", "month"], descending=True).row(0, named=True)
    date_range = (
        f"{min_row['year']:04d}-{min_row['month']:02d}",
        f"{max_row['year']:04d}-{max_row['month']:02d}",
    )
    log.info("Dataset: %d rows | %d banks | %s -> %s", df_rows, df_banks, *date_range)

    # ── Step 4: KPIs ──────────────────────────────────────────────────
    log.info("--- KPI Calculator ---")
    kpi_result = KPICalculator(df).compute()

    # ── Step 5: Market Share ──────────────────────────────────────────
    log.info("--- Market Share Calculator ---")
    ms_result = MarketShareCalculator(df).compute()

    # ── Step 6: Growth ────────────────────────────────────────────────
    log.info("--- Growth Calculator ---")
    growth_result = GrowthCalculator(df).compute()

    # ── Step 7: Productivity ──────────────────────────────────────────
    log.info("--- Productivity Calculator ---")
    prod_result = ProductivityCalculator(df).compute()

    # ── Step 8: Rankings ──────────────────────────────────────────────
    log.info("--- Rankings Calculator ---")
    rank_result = RankingsCalculator(df, growth_result.periodic).compute()

    # ── Step 9: Trends ────────────────────────────────────────────────
    log.info("--- Trends Calculator ---")
    trend_result = TrendsCalculator(
        df,
        kpi_monthly=kpi_result.monthly,
        kpi_by_category=kpi_result.by_category,
    ).compute()

    # ── Step 10: Export ───────────────────────────────────────────────
    log.info("--- Analytics Exporter ---")
    exporter = AnalyticsExporter(args.output_dir)
    export_result = exporter.export(
        kpi_monthly=kpi_result.monthly,
        kpi_by_category=kpi_result.by_category,
        market_share=ms_result.by_bank,
        growth_periodic=growth_result.periodic,
        growth_cagr=growth_result.cagr,
        productivity=prod_result.by_bank,
        top_bottom=rank_result.top_bottom,
        latest_snapshot=rank_result.latest_snapshot,
        fastest_growing=rank_result.fastest_growing,
        system_trends=trend_result.system_trends,
        category_trends=trend_result.category_trends,
        bank_trends=trend_result.bank_trends,
    )

    # ── Step 11: Write report ─────────────────────────────────────────
    log.info("Writing analytics_report.json...")
    args.report_dir.mkdir(parents=True, exist_ok=True)
    report = build_report(args, df_rows, df_banks, date_range, export_result)
    report_path = args.report_dir / "analytics_report.json"
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    log.info("  Written: %s", report_path)

    # ── Summary ───────────────────────────────────────────────────────
    log.info("=" * 70)
    log.info("ANALYTICS SUMMARY")
    log.info("  Input rows      : %d  (%d unique banks)", df_rows, df_banks)
    log.info("  Date range      : %s -> %s", *date_range)
    log.info("  KPI months      : %d  (system)  |  %d (category-month rows)",
             kpi_result.months_computed, kpi_result.by_category.height)
    log.info("  Market share    : %d bank-month rows", ms_result.rows_computed)
    log.info("  Growth rows     : %d periodic  |  %d CAGR",
             growth_result.rows_computed, growth_result.cagr.height)
    log.info("  Productivity    : %d bank-month rows", prod_result.rows_computed)
    log.info("  Rankings        : %d top-bottom  |  %d fastest-growing",
             rank_result.top_bottom.height, rank_result.fastest_growing.height)
    log.info("  Trend rows      : %d system  |  %d category  |  %d bank",
             trend_result.system_trends.height,
             trend_result.category_trends.height,
             trend_result.bank_trends.height)
    log.info("")
    log.info("  Files written:")
    for fname in export_result.files_written:
        log.info(
            "    %-30s  %d rows  %.1f KB",
            fname,
            export_result.row_counts[fname],
            export_result.file_sizes[fname] / 1024,
        )
    log.info("  Total output    : %.1f KB", export_result.total_bytes / 1024)
    log.info("  Report          : %s", report_path)
    log.info("  Log             : %s", args.log_dir / "analytics.log")
    log.info("=" * 70)

    return 0


if __name__ == "__main__":
    sys.exit(main())
