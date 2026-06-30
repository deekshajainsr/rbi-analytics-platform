"""
report_generator.py
===================
Generates ``reports/schema_mapping_report.json`` from a list of
:class:`~analytics.standardization.workbook_transformer.TransformResult` objects.

The report contains:
  - report metadata (counts, canonical column list)
  - validation outcome (canonical-schema consistency check)
  - per-schema summary (mapped/null column counts)
  - per-workbook detail (mapped columns, null columns, warnings, row count)
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from analytics.standardization.canonical_schema import CANONICAL_COLUMN_NAMES
from analytics.standardization.workbook_transformer import TransformResult

logger = logging.getLogger(__name__)

_REPORT_VERSION = "1.0.0"


class ReportGenerator:
    """
    Builds ``reports/schema_mapping_report.json`` from completed transform results.

    Usage::

        generator = ReportGenerator()
        path = generator.generate(results, report_dir=Path("reports"))
    """

    def generate(
        self,
        results: list[TransformResult],
        report_dir: Path,
    ) -> Path:
        """
        Serialise results to ``reports/schema_mapping_report.json``.

        Returns the path of the written file.
        """
        report_dir.mkdir(parents=True, exist_ok=True)
        out_path = report_dir / "schema_mapping_report.json"

        ok_results    = [r for r in results if r.status == "ok"]
        error_results = [r for r in results if r.status == "error"]

        schema_summary = self._build_schema_summary(results)
        workbook_details = self._build_workbook_details(results)
        validation = self._validate_canonical_consistency(ok_results)

        report: dict = {
            "report_metadata": {
                "version":              _REPORT_VERSION,
                "generated_at":         datetime.now(timezone.utc).isoformat(),
                "total_workbooks":      len(results),
                "successful":           len(ok_results),
                "failed":               len(error_results),
                "canonical_column_count": len(CANONICAL_COLUMN_NAMES),
                "canonical_columns":    list(CANONICAL_COLUMN_NAMES),
            },
            "validation": validation,
            "schema_summary":    schema_summary,
            "workbook_details":  workbook_details,
        }

        out_path.write_text(
            json.dumps(report, indent=2, ensure_ascii=False, default=str),
            encoding="utf-8",
        )
        logger.info("Mapping report written: %s", out_path)
        return out_path

    # ------------------------------------------------------------------
    # Private builders
    # ------------------------------------------------------------------

    @staticmethod
    def _build_schema_summary(results: list[TransformResult]) -> list[dict]:
        """One summary entry per schema variant."""
        by_schema: dict[str, list[TransformResult]] = {}
        for r in results:
            by_schema.setdefault(r.schema_id, []).append(r)

        summaries: list[dict] = []
        for schema_id, group in sorted(by_schema.items()):
            ok_group = [r for r in group if r.status == "ok" and r.mapped_columns]
            null_cols: list[str] = []
            mapped_count = 0
            if ok_group:
                null_cols   = ok_group[0].null_columns
                mapped_count = len([m for m in ok_group[0].mapped_columns if m.mapped])

            summaries.append({
                "schema_id":           schema_id,
                "workbook_count":      len(group),
                "mapped_column_count": mapped_count,
                "null_column_count":   len(null_cols),
                "null_columns":        null_cols,
                "workbook_keys": sorted(r.manifest_key for r in group),
            })
        return summaries

    @staticmethod
    def _build_workbook_details(results: list[TransformResult]) -> list[dict]:
        """One detail entry per workbook."""
        details: list[dict] = []
        for r in sorted(results, key=lambda x: x.manifest_key):
            warnings = list(r.warnings)
            unmapped = [m.source_label for m in r.mapped_columns if not m.mapped]
            if unmapped:
                warnings.append(f"Positions out of range (not mapped): {unmapped}")

            entry: dict = {
                "manifest_key":      r.manifest_key,
                "detected_schema":   r.schema_id,
                "status":            r.status,
                "row_count":         r.row_count,
                "skipped_positions": r.skipped_positions,
                "mapped_columns": [
                    {
                        "position":     m.position,
                        "source_label": m.source_label,
                        "canonical":    m.canonical,
                    }
                    for m in r.mapped_columns
                    if m.mapped
                ],
                "null_columns":  r.null_columns,
                "warnings":      warnings,
            }
            if r.error_message:
                entry["error_message"] = r.error_message

            details.append(entry)
        return details

    @staticmethod
    def _validate_canonical_consistency(
        ok_results: list[TransformResult],
    ) -> dict:
        """
        Verify that every successful DataFrame has exactly the canonical columns
        in the canonical order.  Fail loudly by listing every violation.
        """
        errors: list[str] = []
        expected = list(CANONICAL_COLUMN_NAMES)

        for r in ok_results:
            if r.df is None:
                continue
            actual = list(r.df.columns)
            if actual != expected:
                missing = [c for c in expected if c not in actual]
                extra   = [c for c in actual   if c not in expected]
                if missing:
                    errors.append(f"{r.manifest_key}: missing columns {missing}")
                if extra:
                    errors.append(f"{r.manifest_key}: extra columns {extra}")
                if not missing and not extra:
                    diverge = next(
                        i for i, (a, e) in enumerate(zip(actual, expected)) if a != e
                    )
                    errors.append(
                        f"{r.manifest_key}: wrong column order "
                        f"(first divergence at index {diverge}: "
                        f"got {actual[diverge]!r}, expected {expected[diverge]!r})"
                    )

        return {
            "canonical_schema_consistent": len(errors) == 0,
            "checked_workbooks": len(ok_results),
            "violations":        errors,
        }
