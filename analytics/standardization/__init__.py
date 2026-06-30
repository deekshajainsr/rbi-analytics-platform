"""
analytics.standardization
=========================
Schema standardization pipeline for RBI Bank-wise ATM/POS/Card Statistics.

Converts all workbook schema variants into one canonical polars DataFrame
schema while preserving every original cell value.

Public API
----------
CanonicalColumn, CanonicalSchema
    Canonical column definitions and validation.

SchemaDetector, WorkbookSchemaInfo
    Reads schema_report.json and provides per-workbook metadata.

SchemaMapper, SchemaMapping, ColumnMapping
    Domain-knowledge mapping: column position -> canonical name.
    Serialises to / loads from config/schema_mapping.yaml.

WorkbookTransformer, TransformResult
    Reads raw Excel files and produces canonical polars DataFrames.

ReportGenerator
    Writes reports/schema_mapping_report.json.

Example
-------
>>> from pathlib import Path
>>> from analytics.standardization import (
...     SchemaDetector, SchemaMapper, WorkbookTransformer, ReportGenerator
... )
>>> detector   = SchemaDetector.from_report(Path("reports/schema_report.json"))
>>> mapper     = SchemaMapper.from_builtin()
>>> mapper.save_yaml(Path("config/schema_mapping.yaml"), detector)
>>> transformer = WorkbookTransformer(mapper, data_dir=Path("data/raw"))
>>> results    = transformer.transform_all(list(detector.workbooks.values()))
>>> ReportGenerator().generate(results, Path("reports"))
"""

from .canonical_schema import (
    CanonicalColumn,
    CanonicalSchema,
    CANONICAL_COLUMNS,
    CANONICAL_COLUMN_NAMES,
    METADATA_COLUMNS,
)
from .schema_detector import SchemaDetector, WorkbookSchemaInfo
from .schema_mapper import (
    SchemaMapper,
    SchemaMapping,
    ColumnMapping,
)
from .workbook_transformer import WorkbookTransformer, TransformResult, ColumnAudit
from .report_generator import ReportGenerator

__all__ = [
    # Canonical schema
    "CanonicalColumn",
    "CanonicalSchema",
    "CANONICAL_COLUMNS",
    "CANONICAL_COLUMN_NAMES",
    "METADATA_COLUMNS",
    # Detection
    "SchemaDetector",
    "WorkbookSchemaInfo",
    # Mapping
    "SchemaMapper",
    "SchemaMapping",
    "ColumnMapping",
    # Transformation
    "WorkbookTransformer",
    "TransformResult",
    "ColumnAudit",
    # Reporting
    "ReportGenerator",
]

__version__ = "1.0.0"
