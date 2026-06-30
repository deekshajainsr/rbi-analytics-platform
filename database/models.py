"""
models.py
=========
SQLAlchemy 2.x ORM models for every table in the RBI Analytics database.

Table inventory
---------------
master_bank_statistics — full master dataset (bank rows only)
kpi_summary            — system-level and category-level monthly KPIs
market_share           — per-bank market share percentages per month
growth_periodic        — MoM %, YoY %, rolling-3 average per bank per month
growth_cagr            — annualised CAGR per bank per metric
productivity           — per-terminal and per-card productivity ratios
rankings               — top/bottom/fastest-growing bank rankings
trend_data             — long-format tidy time series (system/category/bank)

NULL handling in composite PKs
-------------------------------
PostgreSQL treats two NULL values as not equal in unique constraints, which
would allow duplicate rows for nullable PK columns.  To avoid this, the loader
coerces specific nullable columns to an empty string sentinel ('') before
insert so the PK uniqueness guarantee holds.  Affected columns are:

  kpi_summary.bank_category      ('' for granularity='system' rows)
  rankings.rank_type             ('' for ranking_type='fastest_growing' rows)
  trend_data.standardized_bank_name  ('' for scope='system' and scope='category')
  trend_data.bank_category           ('' for scope='system' and scope='bank')
"""

from __future__ import annotations

from typing import Optional

from sqlalchemy import (
    BigInteger,
    Date,
    Double,
    Index,
    Integer,
    SmallInteger,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from database.base import Base


# ---------------------------------------------------------------------------
# 1. master_bank_statistics
# ---------------------------------------------------------------------------

class MasterBankStatistics(Base):
    """
    Full master dataset — bank rows only.

    Source: data/master/master_bank_statistics.parquet (filtered to row_type='bank').
    Primary key: (year, month, standardized_bank_name).
    """

    __tablename__ = "master_bank_statistics"
    __table_args__ = (
        # Composite PK columns are already indexed by PostgreSQL.
        # Additional indexes for common dashboard filter patterns:
        Index("ix_master_ym",       "year", "month"),           # monthly totals queries
        Index("ix_master_bank",     "standardized_bank_name"),  # per-bank queries
        Index("ix_master_category", "bank_category"),           # category drill-down
        Index("ix_master_date",     "report_date"),             # date-range filters
    )

    # ── Primary key ───────────────────────────────────────────────────────
    year:                    Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    month:                   Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    standardized_bank_name:  Mapped[str] = mapped_column(Text,         primary_key=True)

    # ── Bank / report metadata ─────────────────────────────────────────────
    manifest_key:        Mapped[Optional[str]]  = mapped_column(Text)
    source_schema:       Mapped[Optional[str]]  = mapped_column(Text)
    row_type:            Mapped[Optional[str]]  = mapped_column(Text)
    serial_no:           Mapped[Optional[int]]  = mapped_column(SmallInteger)
    bank_name:           Mapped[Optional[str]]  = mapped_column(Text)
    original_bank_name:  Mapped[Optional[str]]  = mapped_column(Text)
    bank_category:       Mapped[Optional[str]]  = mapped_column(Text)
    source_file:         Mapped[Optional[str]]  = mapped_column(Text)
    schema_version:      Mapped[Optional[str]]  = mapped_column(Text)
    report_year:         Mapped[Optional[int]]  = mapped_column(SmallInteger)
    report_month:        Mapped[Optional[int]]  = mapped_column(SmallInteger)
    report_date:         Mapped[Optional[Date]] = mapped_column(Date)

    # ── Infrastructure counts (end-of-month outstanding) ───────────────────
    atm_crm_onsite:           Mapped[Optional[int]] = mapped_column(BigInteger)
    atm_crm_offsite:          Mapped[Optional[int]] = mapped_column(BigInteger)
    pos_count:                Mapped[Optional[int]] = mapped_column(BigInteger)
    pos_online:               Mapped[Optional[int]] = mapped_column(BigInteger)
    pos_offline:              Mapped[Optional[int]] = mapped_column(BigInteger)
    micro_atm:                Mapped[Optional[int]] = mapped_column(BigInteger)
    bharat_qr:                Mapped[Optional[int]] = mapped_column(BigInteger)
    upi_qr:                   Mapped[Optional[int]] = mapped_column(BigInteger)
    credit_cards_outstanding: Mapped[Optional[int]] = mapped_column(BigInteger)
    debit_cards_outstanding:  Mapped[Optional[int]] = mapped_column(BigInteger)

    # ── Credit card transactions ────────────────────────────────────────────
    cc_pos_txn_vol:          Mapped[Optional[int]]   = mapped_column(BigInteger)
    cc_pos_txn_val_lakh:     Mapped[Optional[float]] = mapped_column(Double)
    cc_online_txn_vol:       Mapped[Optional[int]]   = mapped_column(BigInteger)
    cc_online_txn_val_lakh:  Mapped[Optional[float]] = mapped_column(Double)
    cc_other_txn_vol:        Mapped[Optional[int]]   = mapped_column(BigInteger)
    cc_other_txn_val_lakh:   Mapped[Optional[float]] = mapped_column(Double)
    cc_atm_withdraw_vol:     Mapped[Optional[int]]   = mapped_column(BigInteger)
    cc_atm_withdraw_val_lakh:Mapped[Optional[float]] = mapped_column(Double)
    cc_atm_txn_vol:          Mapped[Optional[int]]   = mapped_column(BigInteger)
    cc_atm_txn_val_lakh:     Mapped[Optional[float]] = mapped_column(Double)

    # ── Debit card transactions ─────────────────────────────────────────────
    dc_pos_txn_vol:           Mapped[Optional[int]]   = mapped_column(BigInteger)
    dc_pos_txn_val_lakh:      Mapped[Optional[float]] = mapped_column(Double)
    dc_online_txn_vol:        Mapped[Optional[int]]   = mapped_column(BigInteger)
    dc_online_txn_val_lakh:   Mapped[Optional[float]] = mapped_column(Double)
    dc_other_txn_vol:         Mapped[Optional[int]]   = mapped_column(BigInteger)
    dc_other_txn_val_lakh:    Mapped[Optional[float]] = mapped_column(Double)
    dc_atm_withdraw_vol:      Mapped[Optional[int]]   = mapped_column(BigInteger)
    dc_atm_withdraw_val_lakh: Mapped[Optional[float]] = mapped_column(Double)
    dc_pos_withdraw_vol:      Mapped[Optional[int]]   = mapped_column(BigInteger)
    dc_pos_withdraw_val_lakh: Mapped[Optional[float]] = mapped_column(Double)
    dc_atm_txn_vol:           Mapped[Optional[int]]   = mapped_column(BigInteger)
    dc_atm_txn_val_lakh:      Mapped[Optional[float]] = mapped_column(Double)


# ---------------------------------------------------------------------------
# 2. kpi_summary
# ---------------------------------------------------------------------------

class KpiSummary(Base):
    """
    System-level and category-level monthly KPIs.

    Source: data/analytics/kpi_summary.parquet.
    Primary key: (year, month, granularity, bank_category).

    NULL coercion: bank_category is '' for granularity='system' rows
    (PostgreSQL treats NULL != NULL in unique constraints).
    """

    __tablename__ = "kpi_summary"
    __table_args__ = (
        Index("ix_kpi_ym",          "year", "month"),   # monthly queries
        Index("ix_kpi_granularity", "granularity"),     # system vs category split
    )

    year:         Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    month:        Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    granularity:  Mapped[str] = mapped_column(Text,         primary_key=True)
    bank_category:Mapped[str] = mapped_column(Text,         primary_key=True)

    total_banks:        Mapped[Optional[int]]   = mapped_column(Integer)
    total_atm:          Mapped[Optional[int]]   = mapped_column(BigInteger)
    total_pos:          Mapped[Optional[int]]   = mapped_column(BigInteger)
    total_credit_cards: Mapped[Optional[int]]   = mapped_column(BigInteger)
    total_debit_cards:  Mapped[Optional[int]]   = mapped_column(BigInteger)
    total_cards:        Mapped[Optional[int]]   = mapped_column(BigInteger)
    cc_total_vol:       Mapped[Optional[int]]   = mapped_column(BigInteger)
    dc_total_vol:       Mapped[Optional[int]]   = mapped_column(BigInteger)
    total_txn_vol:      Mapped[Optional[int]]   = mapped_column(BigInteger)
    cc_total_val_lakh:  Mapped[Optional[float]] = mapped_column(Double)
    dc_total_val_lakh:  Mapped[Optional[float]] = mapped_column(Double)
    total_txn_val_lakh: Mapped[Optional[float]] = mapped_column(Double)
    atm_txn_vol:        Mapped[Optional[int]]   = mapped_column(BigInteger)
    pos_txn_vol:        Mapped[Optional[int]]   = mapped_column(BigInteger)
    pos_txn_val_lakh:   Mapped[Optional[float]] = mapped_column(Double)


# ---------------------------------------------------------------------------
# 3. market_share
# ---------------------------------------------------------------------------

class MarketShare(Base):
    """
    Per-bank market share percentages for each reporting month.

    Source: data/analytics/market_share.parquet.
    Primary key: (year, month, standardized_bank_name).
    All share columns are expressed as percentages (0–100).
    """

    __tablename__ = "market_share"
    __table_args__ = (
        Index("ix_ms_ym",       "year", "month"),           # monthly queries
        Index("ix_ms_bank",     "standardized_bank_name"),  # per-bank queries
        Index("ix_ms_category", "bank_category"),           # category filter
    )

    year:                   Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    month:                  Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    standardized_bank_name: Mapped[str] = mapped_column(Text,         primary_key=True)

    bank_category:          Mapped[Optional[str]]   = mapped_column(Text)
    atm_share_pct:          Mapped[Optional[float]] = mapped_column(Double)
    pos_share_pct:          Mapped[Optional[float]] = mapped_column(Double)
    credit_card_share_pct:  Mapped[Optional[float]] = mapped_column(Double)
    debit_card_share_pct:   Mapped[Optional[float]] = mapped_column(Double)
    total_card_share_pct:   Mapped[Optional[float]] = mapped_column(Double)
    txn_vol_share_pct:      Mapped[Optional[float]] = mapped_column(Double)
    txn_val_share_pct:      Mapped[Optional[float]] = mapped_column(Double)
    atm_txn_vol_share_pct:  Mapped[Optional[float]] = mapped_column(Double)
    pos_txn_vol_share_pct:  Mapped[Optional[float]] = mapped_column(Double)


# ---------------------------------------------------------------------------
# 4. growth_periodic
# ---------------------------------------------------------------------------

class GrowthPeriodic(Base):
    """
    Month-on-Month %, Year-on-Year %, and rolling-3 averages per bank per month.

    Source: data/analytics/growth_metrics.parquet (growth_type='periodic' rows).
    Primary key: (year, month, standardized_bank_name).
    """

    __tablename__ = "growth_periodic"
    __table_args__ = (
        Index("ix_gp_ym",       "year", "month"),
        Index("ix_gp_bank",     "standardized_bank_name"),
        Index("ix_gp_category", "bank_category"),
    )

    year:                   Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    month:                  Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    standardized_bank_name: Mapped[str] = mapped_column(Text,         primary_key=True)

    bank_category: Mapped[Optional[str]] = mapped_column(Text)

    # ── Raw metric values ────────────────────────────────────────────────
    total_atm:          Mapped[Optional[int]]   = mapped_column(BigInteger)
    total_pos:          Mapped[Optional[int]]   = mapped_column(BigInteger)
    credit_cards:       Mapped[Optional[int]]   = mapped_column(BigInteger)
    debit_cards:        Mapped[Optional[int]]   = mapped_column(BigInteger)
    total_cards:        Mapped[Optional[int]]   = mapped_column(BigInteger)
    cc_total_vol:       Mapped[Optional[int]]   = mapped_column(BigInteger)
    dc_total_vol:       Mapped[Optional[int]]   = mapped_column(BigInteger)
    total_txn_vol:      Mapped[Optional[int]]   = mapped_column(BigInteger)
    cc_total_val_lakh:  Mapped[Optional[float]] = mapped_column(Double)
    dc_total_val_lakh:  Mapped[Optional[float]] = mapped_column(Double)
    total_txn_val_lakh: Mapped[Optional[float]] = mapped_column(Double)

    # ── Rolling 3-month average ──────────────────────────────────────────
    total_atm_roll3:          Mapped[Optional[float]] = mapped_column(Double)
    total_pos_roll3:          Mapped[Optional[float]] = mapped_column(Double)
    credit_cards_roll3:       Mapped[Optional[float]] = mapped_column(Double)
    debit_cards_roll3:        Mapped[Optional[float]] = mapped_column(Double)
    total_cards_roll3:        Mapped[Optional[float]] = mapped_column(Double)
    cc_total_vol_roll3:       Mapped[Optional[float]] = mapped_column(Double)
    dc_total_vol_roll3:       Mapped[Optional[float]] = mapped_column(Double)
    total_txn_vol_roll3:      Mapped[Optional[float]] = mapped_column(Double)
    cc_total_val_lakh_roll3:  Mapped[Optional[float]] = mapped_column(Double)
    dc_total_val_lakh_roll3:  Mapped[Optional[float]] = mapped_column(Double)
    total_txn_val_lakh_roll3: Mapped[Optional[float]] = mapped_column(Double)

    # ── Month-on-Month % change ──────────────────────────────────────────
    total_atm_mom_pct:          Mapped[Optional[float]] = mapped_column(Double)
    total_pos_mom_pct:          Mapped[Optional[float]] = mapped_column(Double)
    credit_cards_mom_pct:       Mapped[Optional[float]] = mapped_column(Double)
    debit_cards_mom_pct:        Mapped[Optional[float]] = mapped_column(Double)
    total_cards_mom_pct:        Mapped[Optional[float]] = mapped_column(Double)
    cc_total_vol_mom_pct:       Mapped[Optional[float]] = mapped_column(Double)
    dc_total_vol_mom_pct:       Mapped[Optional[float]] = mapped_column(Double)
    total_txn_vol_mom_pct:      Mapped[Optional[float]] = mapped_column(Double)
    cc_total_val_lakh_mom_pct:  Mapped[Optional[float]] = mapped_column(Double)
    dc_total_val_lakh_mom_pct:  Mapped[Optional[float]] = mapped_column(Double)
    total_txn_val_lakh_mom_pct: Mapped[Optional[float]] = mapped_column(Double)

    # ── Year-on-Year % change ────────────────────────────────────────────
    total_atm_yoy_pct:          Mapped[Optional[float]] = mapped_column(Double)
    total_pos_yoy_pct:          Mapped[Optional[float]] = mapped_column(Double)
    credit_cards_yoy_pct:       Mapped[Optional[float]] = mapped_column(Double)
    debit_cards_yoy_pct:        Mapped[Optional[float]] = mapped_column(Double)
    total_cards_yoy_pct:        Mapped[Optional[float]] = mapped_column(Double)
    cc_total_vol_yoy_pct:       Mapped[Optional[float]] = mapped_column(Double)
    dc_total_vol_yoy_pct:       Mapped[Optional[float]] = mapped_column(Double)
    total_txn_vol_yoy_pct:      Mapped[Optional[float]] = mapped_column(Double)
    cc_total_val_lakh_yoy_pct:  Mapped[Optional[float]] = mapped_column(Double)
    dc_total_val_lakh_yoy_pct:  Mapped[Optional[float]] = mapped_column(Double)
    total_txn_val_lakh_yoy_pct: Mapped[Optional[float]] = mapped_column(Double)


# ---------------------------------------------------------------------------
# 5. growth_cagr
# ---------------------------------------------------------------------------

class GrowthCagr(Base):
    """
    Compound Annual Growth Rate per bank per metric (first to last data point).

    Source: data/analytics/growth_metrics.parquet (growth_type='cagr' rows).
    Primary key: (standardized_bank_name, metric).
    """

    __tablename__ = "growth_cagr"
    __table_args__ = (
        Index("ix_cagr_metric", "metric"),  # filter by metric across all banks
    )

    standardized_bank_name: Mapped[str] = mapped_column(Text, primary_key=True)
    metric:                 Mapped[str] = mapped_column(Text, primary_key=True)

    first_ym:      Mapped[Optional[str]]   = mapped_column(Text)    # e.g. "2022-01"
    last_ym:       Mapped[Optional[str]]   = mapped_column(Text)
    years_elapsed: Mapped[Optional[float]] = mapped_column(Double)
    cagr_pct:      Mapped[Optional[float]] = mapped_column(Double)


# ---------------------------------------------------------------------------
# 6. productivity
# ---------------------------------------------------------------------------

class Productivity(Base):
    """
    Per-terminal and per-card productivity ratios per bank per month.

    Source: data/analytics/productivity.parquet.
    Primary key: (year, month, standardized_bank_name).
    """

    __tablename__ = "productivity"
    __table_args__ = (
        Index("ix_prod_ym",       "year", "month"),
        Index("ix_prod_bank",     "standardized_bank_name"),
        Index("ix_prod_category", "bank_category"),
    )

    year:                   Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    month:                  Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    standardized_bank_name: Mapped[str] = mapped_column(Text,         primary_key=True)

    bank_category:         Mapped[Optional[str]]   = mapped_column(Text)
    txn_per_atm:           Mapped[Optional[float]] = mapped_column(Double)
    txn_per_pos:           Mapped[Optional[float]] = mapped_column(Double)
    cc_txn_per_atm:        Mapped[Optional[float]] = mapped_column(Double)
    dc_txn_per_atm:        Mapped[Optional[float]] = mapped_column(Double)
    cc_txn_per_pos:        Mapped[Optional[float]] = mapped_column(Double)
    dc_txn_per_pos:        Mapped[Optional[float]] = mapped_column(Double)
    cards_per_atm:         Mapped[Optional[float]] = mapped_column(Double)
    cards_per_pos:         Mapped[Optional[float]] = mapped_column(Double)
    credit_cards_per_atm:  Mapped[Optional[float]] = mapped_column(Double)
    debit_cards_per_atm:   Mapped[Optional[float]] = mapped_column(Double)
    avg_txn_val_lakh:      Mapped[Optional[float]] = mapped_column(Double)
    avg_cc_txn_val_lakh:   Mapped[Optional[float]] = mapped_column(Double)
    avg_dc_txn_val_lakh:   Mapped[Optional[float]] = mapped_column(Double)
    avg_pos_txn_val_lakh:  Mapped[Optional[float]] = mapped_column(Double)


# ---------------------------------------------------------------------------
# 7. rankings
# ---------------------------------------------------------------------------

class Rankings(Base):
    """
    Bank rankings — top/bottom N, latest snapshot, and fastest-growing.

    Source: data/analytics/rankings.parquet.
    Primary key: (ranking_type, rank_type, year, month, metric, rank).

    NULL coercion: rank_type is '' for ranking_type='fastest_growing' rows
    (PostgreSQL treats NULL != NULL in unique constraints).
    """

    __tablename__ = "rankings"
    __table_args__ = (
        Index("ix_rank_ym",          "year", "month"),          # monthly queries
        Index("ix_rank_metric",      "metric"),                 # metric drill-down
        Index("ix_rank_type",        "ranking_type"),           # filter by type
        Index("ix_rank_rank_type",   "rank_type"),              # top vs bottom filter
        Index("ix_rank_bank",        "standardized_bank_name"), # per-bank queries
    )

    ranking_type:           Mapped[str] = mapped_column(Text,         primary_key=True)
    rank_type:              Mapped[str] = mapped_column(Text,         primary_key=True)  # '' for fastest_growing
    year:                   Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    month:                  Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    metric:                 Mapped[str] = mapped_column(Text,         primary_key=True)
    rank:                   Mapped[int] = mapped_column(SmallInteger, primary_key=True)

    standardized_bank_name: Mapped[Optional[str]]   = mapped_column(Text)
    bank_category:          Mapped[Optional[str]]   = mapped_column(Text)
    value:                  Mapped[Optional[float]] = mapped_column(Double)
    yoy_pct:                Mapped[Optional[float]] = mapped_column(Double)


# ---------------------------------------------------------------------------
# 8. trend_data
# ---------------------------------------------------------------------------

class TrendData(Base):
    """
    Long-format tidy time series for visualization — system, category, and bank scopes.

    Source: data/analytics/trend_data.parquet.
    Primary key: (scope, year, month, metric, standardized_bank_name, bank_category).

    NULL coercion:
      standardized_bank_name → '' for scope='system' and scope='category'
      bank_category          → '' for scope='system' and scope='bank'
    """

    __tablename__ = "trend_data"
    __table_args__ = (
        Index("ix_trend_ym",          "year", "month"),          # time-series queries
        Index("ix_trend_scope_metric","scope", "metric"),        # most common dashboard join
        Index("ix_trend_bank",        "standardized_bank_name"), # per-bank time series
        Index("ix_trend_metric",      "metric"),                 # cross-bank metric view
    )

    scope:                  Mapped[str] = mapped_column(Text,         primary_key=True)
    year:                   Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    month:                  Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    metric:                 Mapped[str] = mapped_column(Text,         primary_key=True)
    standardized_bank_name: Mapped[str] = mapped_column(Text,         primary_key=True)  # '' for system/category
    bank_category:          Mapped[str] = mapped_column(Text,         primary_key=True)  # '' for system/bank

    report_date: Mapped[Optional[Date]]  = mapped_column(Date)
    value:       Mapped[Optional[float]] = mapped_column(Double)
