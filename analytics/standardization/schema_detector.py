"""
schema_detector.py
==================
Reads reports/schema_report.json (produced by the inspection pipeline) and
exposes per-workbook schema metadata to the transform layer.

No Excel I/O and no openpyxl dependency — this module only reads the JSON
that the inspection module already produced.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class WorkbookSchemaInfo:
    """All schema metadata required to transform one workbook."""

    manifest_key: str
    filename: str
    month: int
    year: int
    schema_id: str
    status: str                  # inspection status: "ok" | "warning" | "error"
    primary_sheet_name: str
    data_start_row: int          # 1-indexed row where bank data begins
    max_row: int                 # last row with content (openpyxl max_row)
    max_col: int                 # column count of the primary sheet


class SchemaDetector:
    """
    Parses schema_report.json and provides per-workbook schema metadata.

    Typical usage
    -------------
    detector = SchemaDetector.from_report(Path("reports/schema_report.json"))
    for key, info in detector.workbooks.items():
        print(info.schema_id, info.data_start_row)
    """

    def __init__(self, report_path: Path) -> None:
        self._path = report_path
        self._workbooks: dict[str, WorkbookSchemaInfo] = {}
        self._raw: dict[str, Any] = {}

    # ------------------------------------------------------------------
    # Constructor
    # ------------------------------------------------------------------

    @classmethod
    def from_report(cls, report_path: Path) -> "SchemaDetector":
        if not report_path.exists():
            raise FileNotFoundError(
                f"Schema report not found: {report_path}\n"
                "Run scripts/inspect_dataset.py first."
            )
        detector = cls(report_path)
        detector._load()
        return detector

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @property
    def workbooks(self) -> dict[str, WorkbookSchemaInfo]:
        return self._workbooks

    @property
    def raw_report(self) -> dict[str, Any]:
        return self._raw

    def get(self, manifest_key: str) -> WorkbookSchemaInfo | None:
        return self._workbooks.get(manifest_key)

    def schema_ids(self) -> list[str]:
        return sorted({w.schema_id for w in self._workbooks.values()})

    def workbooks_by_schema(self) -> dict[str, list[WorkbookSchemaInfo]]:
        result: dict[str, list[WorkbookSchemaInfo]] = {}
        for wb in self._workbooks.values():
            result.setdefault(wb.schema_id, []).append(wb)
        return {k: sorted(v, key=lambda w: (w.year, w.month)) for k, v in result.items()}

    def schema_file_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for wb in self._workbooks.values():
            counts[wb.schema_id] = counts.get(wb.schema_id, 0) + 1
        return counts

    # ------------------------------------------------------------------
    # Private
    # ------------------------------------------------------------------

    def _load(self) -> None:
        logger.debug("Loading schema report: %s", self._path)
        raw: dict[str, Any] = json.loads(self._path.read_text(encoding="utf-8"))
        self._raw = raw

        skipped = 0
        for key, wb in raw.get("workbooks", {}).items():
            ps = wb.get("primary_sheet")
            if ps is None:
                logger.warning("Workbook %s has no primary sheet — skipping transform", key)
                skipped += 1
                continue

            dsr = ps.get("data_start_row")
            if dsr is None:
                logger.warning(
                    "Workbook %s: data_start_row is None (no data detected) — skipping",
                    key,
                )
                skipped += 1
                continue

            schema_id = wb.get("schema_id")
            if not schema_id:
                logger.warning("Workbook %s has no schema_id — skipping", key)
                skipped += 1
                continue

            self._workbooks[key] = WorkbookSchemaInfo(
                manifest_key=key,
                filename=wb["file_info"]["filename"],
                month=wb["month"],
                year=wb["year"],
                schema_id=schema_id,
                status=wb["status"],
                primary_sheet_name=ps["name"],
                data_start_row=dsr,
                max_row=ps["max_row"],
                max_col=ps["max_col"],
            )

        logger.info(
            "SchemaDetector loaded: %d workbooks across %d schema variant(s)"
            "%s",
            len(self._workbooks),
            len(self.schema_ids()),
            f"  ({skipped} skipped)" if skipped else "",
        )
