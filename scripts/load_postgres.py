"""
load_postgres.py
================
CLI orchestrator: load Parquet files into PostgreSQL.

Usage examples
--------------
# Load all tables (idempotent upsert):
    python scripts/load_postgres.py

# Load a single table:
    python scripts/load_postgres.py --table kpi_summary

# Truncate before loading (full refresh):
    python scripts/load_postgres.py --truncate

# Drop and re-create schema, then load everything:
    python scripts/load_postgres.py --rebuild

# Use a custom database config:
    python scripts/load_postgres.py --config /path/to/database.yaml

Exit codes
----------
0 — all requested tables loaded and validated
1 — one or more tables failed or failed validation
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

# ---------------------------------------------------------------------------
# Path bootstrap — allow running from the project root
# ---------------------------------------------------------------------------
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

from database.loader import BulkLoader, TableLoadResult, build_manifest
from database.session import ensure_schema, get_engine, load_config


# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------

def _setup_logging(log_dir: Path) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "postgres_loader.log"

    fmt = "%(asctime)s  %(levelname)-8s  %(name)s — %(message)s"
    logging.basicConfig(
        level=logging.INFO,
        format=fmt,
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Load Parquet analytics data into PostgreSQL.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument(
        "--table", "-t",
        metavar="TABLE",
        help=(
            "Load only this table. Accepts the logical name from the manifest "
            "(e.g. kpi_summary, master_bank_statistics). "
            "Default: load all tables."
        ),
    )
    p.add_argument(
        "--truncate",
        action="store_true",
        default=False,
        help="TRUNCATE each target table before loading (full refresh).",
    )
    p.add_argument(
        "--rebuild",
        action="store_true",
        default=False,
        help=(
            "DROP and re-create the entire schema before loading. "
            "Implies --truncate. WARNING: destroys all existing data."
        ),
    )
    p.add_argument(
        "--config",
        metavar="PATH",
        default=None,
        help="Path to database.yaml config. Defaults to config/database.yaml.",
    )
    p.add_argument(
        "--data-dir",
        metavar="PATH",
        default=None,
        help="Path to the data/ directory. Defaults to <project_root>/data.",
    )
    p.add_argument(
        "--report-dir",
        metavar="PATH",
        default=None,
        help=(
            "Directory to write database_load_report.json. "
            "Defaults to <project_root>/reports."
        ),
    )
    return p


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args   = parser.parse_args(argv)

    log_dir    = _PROJECT_ROOT / "logs"
    report_dir = Path(args.report_dir) if args.report_dir else _PROJECT_ROOT / "reports"
    data_dir   = Path(args.data_dir)   if args.data_dir   else _PROJECT_ROOT / "data"
    config_path = Path(args.config)    if args.config      else None

    _setup_logging(log_dir)
    logger = logging.getLogger("load_postgres")

    # ------------------------------------------------------------------
    # Engine
    # ------------------------------------------------------------------
    logger.info("=" * 60)
    logger.info("RBI Analytics — PostgreSQL Loader")
    logger.info("=" * 60)

    engine_kwargs = {}
    if config_path:
        engine_kwargs["config_path"] = config_path

    try:
        engine = get_engine(**engine_kwargs)
    except Exception as exc:
        logger.error("Failed to create database engine: %s", exc)
        return 1

    # Ensure custom schema exists (no-op for 'public')
    try:
        cfg    = load_config(config_path) if config_path else load_config()
        schema = cfg["connection"].get("schema", "public")
        ensure_schema(engine, schema)
    except Exception as exc:
        logger.error("Schema check failed: %s", exc)
        return 1

    loader = BulkLoader(
        engine=engine,
        batch_size=cfg.get("loader", {}).get("batch_size", 5000),
        log_progress_every=cfg.get("loader", {}).get("log_progress_every", 10_000),
    )

    # ------------------------------------------------------------------
    # Schema management
    # ------------------------------------------------------------------
    if args.rebuild:
        logger.info("--rebuild: dropping existing schema…")
        try:
            loader.drop_schema()
        except Exception as exc:
            logger.error("drop_schema failed: %s", exc)
            return 1

    logger.info("Ensuring schema exists…")
    try:
        loader.create_schema()
    except Exception as exc:
        logger.error("create_schema failed: %s", exc)
        return 1

    # ------------------------------------------------------------------
    # Build manifest and filter by --table if requested
    # ------------------------------------------------------------------
    manifest = build_manifest(data_dir)

    if args.table:
        filtered = [m for m in manifest if m.name == args.table]
        if not filtered:
            valid = [m.name for m in manifest]
            logger.error(
                "Unknown table %r. Valid names: %s", args.table, ", ".join(valid)
            )
            return 1
        manifest = filtered
        logger.info("--table %s: loading 1 table", args.table)
    else:
        logger.info("Loading all %d tables", len(manifest))

    truncate = args.truncate or args.rebuild

    # ------------------------------------------------------------------
    # Load each table
    # ------------------------------------------------------------------
    t_start  = time.monotonic()
    results: list[TableLoadResult] = []

    for entry in manifest:
        logger.info("-" * 50)
        logger.info("Loading table: %s", entry.name)
        result = loader.load_table(entry, truncate=truncate)
        results.append(result)
        _log_result(logger, result)

    total_duration = time.monotonic() - t_start

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------
    passed  = sum(1 for r in results if r.passed_validation and r.error is None)
    failed  = len(results) - passed
    overall = "PASS" if failed == 0 else "FAIL"

    logger.info("=" * 60)
    logger.info("OVERALL: %s  (%d/%d tables)", overall, passed, len(results))
    logger.info("Total duration: %.1f s", total_duration)
    logger.info("=" * 60)

    # ------------------------------------------------------------------
    # Write report
    # ------------------------------------------------------------------
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / "database_load_report.json"

    report = {
        "overall":          overall,
        "tables_loaded":    passed,
        "tables_failed":    failed,
        "total_duration_s": round(total_duration, 2),
        "tables":           [r.to_dict() for r in results],
    }
    report_path.write_text(
        json.dumps(report, indent=2, default=str),
        encoding="utf-8",
    )
    logger.info("Report written: %s", report_path)

    return 0 if failed == 0 else 1


def _log_result(logger: logging.Logger, r: TableLoadResult) -> None:
    status = "OK" if (r.passed_validation and r.error is None) else "FAIL"
    logger.info(
        "%s  [%s]  parquet=%d  skipped=%d  attempted=%d  upserted=%d  "
        "db_after=%d  %.2fs",
        r.table_name, status,
        r.parquet_rows, r.rows_skipped, r.rows_attempted,
        r.rows_upserted, r.db_count_after, r.duration_seconds,
    )
    if r.error:
        logger.error("%s  error: %s", r.table_name, r.error)


if __name__ == "__main__":
    sys.exit(main())
