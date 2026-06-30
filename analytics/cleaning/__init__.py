"""
analytics.cleaning
==================
Data Cleaning & Normalization pipeline for RBI Bank-wise ATM/POS/Card Statistics.

Converts canonical-schema polars DataFrames (all pl.String, 40 columns) produced
by the standardization module into fully-typed, unit-consistent, validated
39-column cleaned DataFrames.

Pipeline stages
---------------
1. ValueCleaner        — whitespace, null sentinels, row classification.
2. DatatypeConverter   — numeric string parsing; Int16/Int64/Float64 casting.
3. UnitNormalizer      — Rs'000 → Lakh conversion; drops _rs000 columns.
4. BankNameCleaner     — spelling/abbreviation normalisation via alias CSV.
5. DataValidator       — data-quality warnings (no rows removed).

Public API
----------
CleaningPipeline, CleaningResult
    Orchestrator — run all stages for one or many workbooks.

ValueCleaner, ValueCleanResult
    Stage 1: whitespace normalisation and row-type classification.

DatatypeConverter, ConversionResult
    Stage 2: numeric string → typed polars columns.

UnitNormalizer, NormalizationResult, CLEANED_COLUMN_NAMES
    Stage 3: unit normalisation and final column ordering.

BankNameCleaner, BankNameCleanResult
    Stage 4: bank name spelling normalisation.

DataValidator, ValidationResult
    Stage 5: data-quality checks.
"""

from .value_cleaner import ValueCleaner, ValueCleanResult
from .datatype_converter import DatatypeConverter, ConversionResult
from .unit_normalizer import UnitNormalizer, NormalizationResult, CLEANED_COLUMN_NAMES
from .bank_name_cleaner import BankNameCleaner, BankNameCleanResult
from .validators import DataValidator, ValidationResult
from .cleaning_pipeline import CleaningPipeline, CleaningResult

__all__ = [
    # Pipeline
    "CleaningPipeline",
    "CleaningResult",
    # Stage 1
    "ValueCleaner",
    "ValueCleanResult",
    # Stage 2
    "DatatypeConverter",
    "ConversionResult",
    # Stage 3
    "UnitNormalizer",
    "NormalizationResult",
    "CLEANED_COLUMN_NAMES",
    # Stage 4
    "BankNameCleaner",
    "BankNameCleanResult",
    # Stage 5
    "DataValidator",
    "ValidationResult",
]

__version__ = "1.0.0"
