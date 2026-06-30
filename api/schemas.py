"""
schemas.py
==========
Pydantic v2 request/response models and shared filter dependencies.

Design notes
------------
* Page[T] is a generic paginated envelope used by every list endpoint.
* All response models use ConfigDict(from_attributes=True) so SQLAlchemy
  ORM instances can be passed directly to Pydantic for serialisation.
* Filter classes are plain __init__ classes consumed by FastAPI as Depends().
* The `sort` parameter accepts a column name; prefix with '-' for descending
  (e.g. sort=-year). Invalid column names return HTTP 400.
"""

from __future__ import annotations

import datetime
from typing import Generic, List, Optional, TypeVar

from fastapi import Query
from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


# ---------------------------------------------------------------------------
# Generic paginated envelope
# ---------------------------------------------------------------------------

class Page(BaseModel, Generic[T]):
    data:   List[T]
    total:  int
    limit:  int
    offset: int


# ---------------------------------------------------------------------------
# /health
# ---------------------------------------------------------------------------

class HealthResponse(BaseModel):
    status:   str
    database: str
    tables:   dict[str, int]


# ---------------------------------------------------------------------------
# /banks
# ---------------------------------------------------------------------------

class BankSummary(BaseModel):
    """Distinct bank identity — returned by GET /banks."""
    model_config = ConfigDict(from_attributes=True)

    standardized_bank_name: str
    bank_name:               Optional[str] = None
    bank_category:           Optional[str] = None


class BankRow(BaseModel):
    """Full master-statistics row — returned by GET /banks/{bank_name}."""
    model_config = ConfigDict(from_attributes=True)

    year:                    int
    month:                   int
    standardized_bank_name:  str
    bank_name:               Optional[str]   = None
    bank_category:           Optional[str]   = None
    report_date:             Optional[datetime.date] = None

    atm_crm_onsite:           Optional[int]   = None
    atm_crm_offsite:          Optional[int]   = None
    pos_count:                Optional[int]   = None
    micro_atm:                Optional[int]   = None
    bharat_qr:                Optional[int]   = None
    upi_qr:                   Optional[int]   = None
    credit_cards_outstanding: Optional[int]   = None
    debit_cards_outstanding:  Optional[int]   = None

    cc_pos_txn_vol:           Optional[int]   = None
    cc_pos_txn_val_lakh:      Optional[float] = None
    cc_online_txn_vol:        Optional[int]   = None
    cc_online_txn_val_lakh:   Optional[float] = None
    cc_other_txn_vol:         Optional[int]   = None
    cc_other_txn_val_lakh:    Optional[float] = None
    cc_atm_withdraw_vol:      Optional[int]   = None
    cc_atm_withdraw_val_lakh: Optional[float] = None
    cc_atm_txn_vol:           Optional[int]   = None
    cc_atm_txn_val_lakh:      Optional[float] = None

    dc_pos_txn_vol:            Optional[int]   = None
    dc_pos_txn_val_lakh:       Optional[float] = None
    dc_online_txn_vol:         Optional[int]   = None
    dc_online_txn_val_lakh:    Optional[float] = None
    dc_other_txn_vol:          Optional[int]   = None
    dc_other_txn_val_lakh:     Optional[float] = None
    dc_atm_withdraw_vol:       Optional[int]   = None
    dc_atm_withdraw_val_lakh:  Optional[float] = None
    dc_pos_withdraw_vol:       Optional[int]   = None
    dc_pos_withdraw_val_lakh:  Optional[float] = None
    dc_atm_txn_vol:            Optional[int]   = None
    dc_atm_txn_val_lakh:       Optional[float] = None


# ---------------------------------------------------------------------------
# /kpi
# ---------------------------------------------------------------------------

class KpiRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    year:          int
    month:         int
    granularity:   str
    bank_category: str

    total_banks:        Optional[int]   = None
    total_atm:          Optional[int]   = None
    total_pos:          Optional[int]   = None
    total_credit_cards: Optional[int]   = None
    total_debit_cards:  Optional[int]   = None
    total_cards:        Optional[int]   = None
    cc_total_vol:       Optional[int]   = None
    dc_total_vol:       Optional[int]   = None
    total_txn_vol:      Optional[int]   = None
    cc_total_val_lakh:  Optional[float] = None
    dc_total_val_lakh:  Optional[float] = None
    total_txn_val_lakh: Optional[float] = None
    atm_txn_vol:        Optional[int]   = None
    pos_txn_vol:        Optional[int]   = None
    pos_txn_val_lakh:   Optional[float] = None


# ---------------------------------------------------------------------------
# /market-share
# ---------------------------------------------------------------------------

class MarketShareRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    year:                   int
    month:                  int
    standardized_bank_name: str
    bank_category:          Optional[str]   = None

    atm_share_pct:          Optional[float] = None
    pos_share_pct:          Optional[float] = None
    credit_card_share_pct:  Optional[float] = None
    debit_card_share_pct:   Optional[float] = None
    total_card_share_pct:   Optional[float] = None
    txn_vol_share_pct:      Optional[float] = None
    txn_val_share_pct:      Optional[float] = None
    atm_txn_vol_share_pct:  Optional[float] = None
    pos_txn_vol_share_pct:  Optional[float] = None


# ---------------------------------------------------------------------------
# /growth  (periodic)
# ---------------------------------------------------------------------------

class GrowthPeriodicRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    year:                   int
    month:                  int
    standardized_bank_name: str
    bank_category:          Optional[str] = None

    total_atm:          Optional[int]   = None
    total_pos:          Optional[int]   = None
    credit_cards:       Optional[int]   = None
    debit_cards:        Optional[int]   = None
    total_cards:        Optional[int]   = None
    cc_total_vol:       Optional[int]   = None
    dc_total_vol:       Optional[int]   = None
    total_txn_vol:      Optional[int]   = None
    cc_total_val_lakh:  Optional[float] = None
    dc_total_val_lakh:  Optional[float] = None
    total_txn_val_lakh: Optional[float] = None

    total_atm_roll3:          Optional[float] = None
    total_pos_roll3:          Optional[float] = None
    credit_cards_roll3:       Optional[float] = None
    debit_cards_roll3:        Optional[float] = None
    total_cards_roll3:        Optional[float] = None
    cc_total_vol_roll3:       Optional[float] = None
    dc_total_vol_roll3:       Optional[float] = None
    total_txn_vol_roll3:      Optional[float] = None
    cc_total_val_lakh_roll3:  Optional[float] = None
    dc_total_val_lakh_roll3:  Optional[float] = None
    total_txn_val_lakh_roll3: Optional[float] = None

    total_atm_mom_pct:          Optional[float] = None
    total_pos_mom_pct:          Optional[float] = None
    credit_cards_mom_pct:       Optional[float] = None
    debit_cards_mom_pct:        Optional[float] = None
    total_cards_mom_pct:        Optional[float] = None
    cc_total_vol_mom_pct:       Optional[float] = None
    dc_total_vol_mom_pct:       Optional[float] = None
    total_txn_vol_mom_pct:      Optional[float] = None
    cc_total_val_lakh_mom_pct:  Optional[float] = None
    dc_total_val_lakh_mom_pct:  Optional[float] = None
    total_txn_val_lakh_mom_pct: Optional[float] = None

    total_atm_yoy_pct:          Optional[float] = None
    total_pos_yoy_pct:          Optional[float] = None
    credit_cards_yoy_pct:       Optional[float] = None
    debit_cards_yoy_pct:        Optional[float] = None
    total_cards_yoy_pct:        Optional[float] = None
    cc_total_vol_yoy_pct:       Optional[float] = None
    dc_total_vol_yoy_pct:       Optional[float] = None
    total_txn_vol_yoy_pct:      Optional[float] = None
    cc_total_val_lakh_yoy_pct:  Optional[float] = None
    dc_total_val_lakh_yoy_pct:  Optional[float] = None
    total_txn_val_lakh_yoy_pct: Optional[float] = None


# ---------------------------------------------------------------------------
# /growth  (cagr)
# ---------------------------------------------------------------------------

class GrowthCagrRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    standardized_bank_name: str
    metric:                 str
    first_ym:               Optional[str]   = None
    last_ym:                Optional[str]   = None
    years_elapsed:          Optional[float] = None
    cagr_pct:               Optional[float] = None


# ---------------------------------------------------------------------------
# /productivity
# ---------------------------------------------------------------------------

class ProductivityRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    year:                   int
    month:                  int
    standardized_bank_name: str
    bank_category:          Optional[str]   = None

    txn_per_atm:           Optional[float] = None
    txn_per_pos:           Optional[float] = None
    cc_txn_per_atm:        Optional[float] = None
    dc_txn_per_atm:        Optional[float] = None
    cc_txn_per_pos:        Optional[float] = None
    dc_txn_per_pos:        Optional[float] = None
    cards_per_atm:         Optional[float] = None
    cards_per_pos:         Optional[float] = None
    credit_cards_per_atm:  Optional[float] = None
    debit_cards_per_atm:   Optional[float] = None
    avg_txn_val_lakh:      Optional[float] = None
    avg_cc_txn_val_lakh:   Optional[float] = None
    avg_dc_txn_val_lakh:   Optional[float] = None
    avg_pos_txn_val_lakh:  Optional[float] = None


# ---------------------------------------------------------------------------
# /rankings
# ---------------------------------------------------------------------------

class RankingRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ranking_type:           str
    rank_type:              str
    year:                   int
    month:                  int
    metric:                 str
    rank:                   int
    standardized_bank_name: Optional[str]   = None
    bank_category:          Optional[str]   = None
    value:                  Optional[float] = None
    yoy_pct:                Optional[float] = None


# ---------------------------------------------------------------------------
# /trends
# ---------------------------------------------------------------------------

class TrendRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    scope:                  str
    year:                   int
    month:                  int
    metric:                 str
    standardized_bank_name: str
    bank_category:          str
    report_date:            Optional[datetime.date] = None
    value:                  Optional[float]         = None


# ---------------------------------------------------------------------------
# Common filter dependency classes
# ---------------------------------------------------------------------------

class YearMonthFilters:
    """year / month / limit / offset / sort shared across most endpoints."""

    def __init__(
        self,
        year:   Optional[int] = Query(None, ge=2000, le=2100, description="Filter by year"),
        month:  Optional[int] = Query(None, ge=1,    le=12,   description="Filter by month (1-12)"),
        limit:  int           = Query(100,  ge=1,    le=5000, description="Max rows"),
        offset: int           = Query(0,    ge=0,             description="Rows to skip"),
        sort:   Optional[str] = Query(None,                   description="Column to sort by. Prefix with '-' for descending, e.g. -year"),
    ):
        self.year   = year
        self.month  = month
        self.limit  = limit
        self.offset = offset
        self.sort   = sort


class BankFilters(YearMonthFilters):
    """Adds category + bank to YearMonthFilters."""

    def __init__(
        self,
        year:     Optional[int] = Query(None, ge=2000, le=2100),
        month:    Optional[int] = Query(None, ge=1,    le=12),
        category: Optional[str] = Query(None, description="Filter by bank_category"),
        bank:     Optional[str] = Query(None, description="Filter by standardized_bank_name"),
        limit:    int           = Query(100,  ge=1, le=5000),
        offset:   int           = Query(0,    ge=0),
        sort:     Optional[str] = Query(None),
    ):
        super().__init__(year=year, month=month, limit=limit, offset=offset, sort=sort)
        self.category = category
        self.bank     = bank
