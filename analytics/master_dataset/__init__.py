"""
analytics.master_dataset
========================
Master Dataset Builder for RBI Bank-wise ATM/POS/Card Statistics.

Reads all 53 cleaned Parquet files from ``data/cleaned/``, appends them into
one analytics-ready master DataFrame, applies the bank merger crosswalk and
category mapping, validates integrity, and exports the result.

Pipeline stages
---------------
1. Read + concatenate all cleaned Parquet files.
2. Add derived metadata columns (report_date, schema_version, …).
3. BankMerger         — crosswalk → original_bank_name / standardized_bank_name.
4. BankCategorizer    — categories CSV → bank_category.
5. IntegrityChecker   — duplicate and coverage checks.
6. MasterDatasetExporter — write Parquet + CSV.

Public API
----------
MasterDatasetBuilder, BuildResult
    Orchestrates all build stages.

BankMerger, MergerResult
    Applies the bank name crosswalk.

BankCategorizer, CategoryResult
    Assigns banks to RBI categories.

IntegrityChecker, IntegrityResult
    Data quality validation.

MasterDatasetExporter, ExportResult
    Writes output files.
"""

from .merger import BankMerger, MergerResult
from .bank_categories import BankCategorizer, CategoryResult
from .integrity import IntegrityChecker, IntegrityResult
from .builder import MasterDatasetBuilder, BuildResult
from .exporter import MasterDatasetExporter, ExportResult

__all__ = [
    "BankMerger",
    "MergerResult",
    "BankCategorizer",
    "CategoryResult",
    "IntegrityChecker",
    "IntegrityResult",
    "MasterDatasetBuilder",
    "BuildResult",
    "MasterDatasetExporter",
    "ExportResult",
]

__version__ = "1.0.0"
