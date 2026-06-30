"""
analytics.inspection
====================
Read-only dataset inspection module for the RBI ATM/POS/Card Statistics pipeline.

Public API
----------
DatasetInspector
    Entry point: inspects all workbooks in a directory.

WorkbookInspector
    Inspects a single workbook (useful for unit testing).

ExcelReader
    Low-level openpyxl adapter (injectable for mocking).

Models
    All result dataclasses and enumerations live in :mod:`.models`.

Example
-------
>>> from analytics.inspection import DatasetInspector
>>> from pathlib import Path
>>> inspector = DatasetInspector(
...     data_dir=Path("data/raw"),
...     manifest_path=Path("download_manifest.json"),
... )
>>> result = inspector.run()
>>> print(result.schema_count)
"""

from .excel_reader import ExcelReader
from .inspector import (
    DatasetInspector,
    DataTypeDetector,
    HeaderDetector,
    SchemaClassifier,
    SheetInspector,
    WorkbookInspector,
)
from .models import (
    ColumnMetadata,
    DataType,
    DatasetInspectionResult,
    FileInfo,
    InspectionStatus,
    MergedCellRange,
    QualityWarning,
    SchemaSignature,
    SheetMetadata,
    WarningSeverity,
    WorkbookInspectionResult,
    _serialise,
)

__all__ = [
    # Orchestration
    "DatasetInspector",
    "WorkbookInspector",
    "SheetInspector",
    "SchemaClassifier",
    # Detectors
    "DataTypeDetector",
    "HeaderDetector",
    # I/O adapter
    "ExcelReader",
    # Models
    "ColumnMetadata",
    "DataType",
    "DatasetInspectionResult",
    "FileInfo",
    "InspectionStatus",
    "MergedCellRange",
    "QualityWarning",
    "SchemaSignature",
    "SheetMetadata",
    "WarningSeverity",
    "WorkbookInspectionResult",
    # Serialisation
    "_serialise",
]

__version__ = "1.0.0"
