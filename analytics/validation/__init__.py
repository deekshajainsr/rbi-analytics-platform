"""
analytics.validation
====================
Read-only validation module for the RBI analytics pipeline.

Validates every analytical output against the master dataset.
Does NOT modify any datasets.

Public API
----------
IntegrityValidator   — duplicate rows, impossible values (master dataset)
KPIValidator         — KPI totals vs master recomputation
MarketShareValidator — per-month share sums must equal 100%
GrowthValidator      — MoM and YoY recomputation
RankingsValidator    — top-10 / bottom-10 recomputation
ProductivityValidator — productivity ratio recomputation

ValidationCheck, ValidatorResult — result types
CRITICAL, WARNING, INFO          — severity constants
"""

from .base import ValidationCheck, ValidatorResult, CRITICAL, WARNING, INFO
from .integrity import IntegrityValidator
from .kpi import KPIValidator
from .market_share import MarketShareValidator
from .growth import GrowthValidator
from .rankings import RankingsValidator
from .productivity import ProductivityValidator

__all__ = [
    "ValidationCheck",
    "ValidatorResult",
    "CRITICAL",
    "WARNING",
    "INFO",
    "IntegrityValidator",
    "KPIValidator",
    "MarketShareValidator",
    "GrowthValidator",
    "RankingsValidator",
    "ProductivityValidator",
]

__version__ = "1.0.0"
