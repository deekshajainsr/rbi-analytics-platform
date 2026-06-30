"""
analytics.metrics
=================
Analytics Engine for RBI Bank-wise ATM/POS/Card Statistics.

Public API
----------
DataFilter          — load master Parquet; add derived columns; convenience filters
KPICalculator       — system-level and category-level monthly KPIs
MarketShareCalculator — per-bank market share percentages
GrowthCalculator    — MoM, YoY, CAGR, rolling-3 growth metrics
ProductivityCalculator — per-terminal and per-card productivity ratios
RankingsCalculator  — top/bottom/fastest-growing bank rankings
TrendsCalculator    — long-format tidy time series for visualization
AnalyticsExporter   — write all analytics frames to data/analytics/
"""

from .filters import DataFilter, KEY_METRICS
from .kpi import KPICalculator, KPIResult
from .market_share import MarketShareCalculator, MarketShareResult
from .growth import GrowthCalculator, GrowthResult
from .productivity import ProductivityCalculator, ProductivityResult
from .rankings import RankingsCalculator, RankingsResult
from .trends import TrendsCalculator, TrendsResult
from .exporter import AnalyticsExporter, AnalyticsExportResult

__all__ = [
    "DataFilter",
    "KEY_METRICS",
    "KPICalculator",
    "KPIResult",
    "MarketShareCalculator",
    "MarketShareResult",
    "GrowthCalculator",
    "GrowthResult",
    "ProductivityCalculator",
    "ProductivityResult",
    "RankingsCalculator",
    "RankingsResult",
    "TrendsCalculator",
    "TrendsResult",
    "AnalyticsExporter",
    "AnalyticsExportResult",
]

__version__ = "1.0.0"
