"""
cleaning_pipeline.py
====================
Orchestrates the full Data Cleaning & Normalization pipeline.

Pipeline stages (in order)
---------------------------
1. ValueCleaner        — whitespace trim, null-sentinel replacement, row classification.
2. DatatypeConverter   — parse numeric strings; cast to Int16/Int64/Float64.
3. UnitNormalizer      — convert Rs'000 → Lakh; drop _rs000 columns; reorder to
                         39-column cleaned schema.
4. BankNameCleaner     — strip trailing periods; apply alias substitutions.
5. DataValidator       — surface data-quality warnings (no rows removed).

Each stage returns its own result dataclass; all are collected in
``CleaningResult`` for reporting.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl

from analytics.cleaning.bank_name_cleaner import BankNameCleaner, BankNameCleanResult
from analytics.cleaning.datatype_converter import DatatypeConverter, ConversionResult
from analytics.cleaning.unit_normalizer import UnitNormalizer, NormalizationResult
from analytics.cleaning.validators import DataValidator, ValidationResult
from analytics.cleaning.value_cleaner import ValueCleaner, ValueCleanResult

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class CleaningResult:
    """Aggregated result of running the full cleaning pipeline on one workbook."""

    manifest_key: str
    schema_id: str
    status: str                         # "ok" | "error"
    error_message: str | None
    df: pl.DataFrame | None

    value_clean: ValueCleanResult       = field(default_factory=ValueCleanResult)
    conversion: ConversionResult        = field(default_factory=ConversionResult)
    normalization: NormalizationResult  = field(default_factory=NormalizationResult)
    bank_name_clean: BankNameCleanResult = field(default_factory=BankNameCleanResult)
    validation: ValidationResult        = field(default_factory=ValidationResult)

    @property
    def row_count(self) -> int:
        return len(self.df) if self.df is not None else 0

    @property
    def bank_row_count(self) -> int:
        if self.df is None or "row_type" not in self.df.columns:
            return 0
        return int((self.df["row_type"] == "bank").sum())


# ---------------------------------------------------------------------------
# CleaningPipeline
# ---------------------------------------------------------------------------

class CleaningPipeline:
    """
    Runs all cleaning stages in sequence for each workbook DataFrame.

    Parameters
    ----------
    units_yaml:
        Path to ``config/units.yaml``.
    aliases_csv:
        Path to ``config/bank_name_aliases.csv``.
    """

    def __init__(self, units_yaml: Path, aliases_csv: Path) -> None:
        self._value_cleaner    = ValueCleaner()
        self._type_converter   = DatatypeConverter()
        self._unit_normalizer  = UnitNormalizer(units_yaml)
        self._bank_name_cleaner = BankNameCleaner(aliases_csv)
        self._validator        = DataValidator()

    def clean(
        self,
        df: pl.DataFrame,
        manifest_key: str,
        schema_id: str = "",
    ) -> CleaningResult:
        """
        Run the full pipeline on a single canonical DataFrame.

        Never raises — errors are captured in ``CleaningResult.error_message``.
        """
        logger.info("Cleaning %-12s  [%s]", manifest_key, schema_id)
        try:
            return self._clean(df, manifest_key, schema_id)
        except Exception as exc:
            logger.error(
                "Cleaning failed for %s: %s", manifest_key, exc, exc_info=True
            )
            return CleaningResult(
                manifest_key=manifest_key,
                schema_id=schema_id,
                status="error",
                error_message=str(exc),
                df=None,
            )

    def clean_all(
        self,
        workbooks: dict[str, tuple[pl.DataFrame, str]],
    ) -> list[CleaningResult]:
        """
        Clean every workbook in *workbooks*.

        Parameters
        ----------
        workbooks:
            ``{manifest_key: (df, schema_id)}`` mapping.

        Returns
        -------
        list of :class:`CleaningResult` in manifest_key order.
        """
        return [
            self.clean(df, key, schema_id)
            for key, (df, schema_id) in sorted(workbooks.items())
        ]

    # ------------------------------------------------------------------
    # Core pipeline
    # ------------------------------------------------------------------

    def _clean(
        self, df: pl.DataFrame, manifest_key: str, schema_id: str
    ) -> CleaningResult:
        label = manifest_key

        # Stage 1 — ValueCleaner
        df, vc_result = self._value_cleaner.clean(df, label=label)

        # Stage 2 — DatatypeConverter
        df, conv_result = self._type_converter.convert(df, label=label)

        # Stage 3 — UnitNormalizer
        df, norm_result = self._unit_normalizer.normalize(df, label=label)

        # Stage 4 — BankNameCleaner
        df, bn_result = self._bank_name_cleaner.clean(df, label=label)

        # Stage 5 — DataValidator
        val_result = self._validator.validate(df, label=label)

        return CleaningResult(
            manifest_key=manifest_key,
            schema_id=schema_id,
            status="ok",
            error_message=None,
            df=df,
            value_clean=vc_result,
            conversion=conv_result,
            normalization=norm_result,
            bank_name_clean=bn_result,
            validation=val_result,
        )
