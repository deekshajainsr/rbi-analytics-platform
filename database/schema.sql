-- =============================================================================
-- schema.sql
-- RBI Analytics Platform — PostgreSQL reference DDL
--
-- This file is DOCUMENTATION only.  The authoritative schema is managed by
-- SQLAlchemy via Base.metadata.create_all(engine) (see database/models.py).
-- Run this file directly to create the schema in an empty database, or use
-- scripts/load_postgres.py --rebuild to let the ORM do it.
--
-- NULL coercion note
-- ------------------
-- PostgreSQL treats NULL != NULL in unique constraints, which would allow
-- duplicate rows on nullable PK columns.  The loader coerces these columns
-- to '' (empty string) before insert so the PK uniqueness guarantee holds.
-- Affected columns are documented on each table.
--
-- Table inventory
-- ---------------
--   1. master_bank_statistics
--   2. kpi_summary
--   3. market_share
--   4. growth_periodic
--   5. growth_cagr
--   6. productivity
--   7. rankings
--   8. trend_data
-- =============================================================================


-- =============================================================================
-- 1. master_bank_statistics
--    Full master dataset — bank rows only (row_type = 'bank').
--    PK: (year, month, standardized_bank_name)
-- =============================================================================

CREATE TABLE IF NOT EXISTS master_bank_statistics (
    -- Primary key
    year                     SMALLINT    NOT NULL,
    month                    SMALLINT    NOT NULL,
    standardized_bank_name   TEXT        NOT NULL,

    -- Bank / report metadata
    manifest_key             TEXT,
    source_schema            TEXT,
    row_type                 TEXT,
    serial_no                SMALLINT,
    bank_name                TEXT,
    original_bank_name       TEXT,
    bank_category            TEXT,
    source_file              TEXT,
    schema_version           TEXT,
    report_year              SMALLINT,
    report_month             SMALLINT,
    report_date              DATE,

    -- Infrastructure counts (end-of-month outstanding)
    atm_crm_onsite            BIGINT,
    atm_crm_offsite           BIGINT,
    pos_count                 BIGINT,
    pos_online                BIGINT,
    pos_offline               BIGINT,
    micro_atm                 BIGINT,
    bharat_qr                 BIGINT,
    upi_qr                    BIGINT,
    credit_cards_outstanding  BIGINT,
    debit_cards_outstanding   BIGINT,

    -- Credit card transactions
    cc_pos_txn_vol            BIGINT,
    cc_pos_txn_val_lakh       DOUBLE PRECISION,
    cc_online_txn_vol         BIGINT,
    cc_online_txn_val_lakh    DOUBLE PRECISION,
    cc_other_txn_vol          BIGINT,
    cc_other_txn_val_lakh     DOUBLE PRECISION,
    cc_atm_withdraw_vol       BIGINT,
    cc_atm_withdraw_val_lakh  DOUBLE PRECISION,
    cc_atm_txn_vol            BIGINT,
    cc_atm_txn_val_lakh       DOUBLE PRECISION,

    -- Debit card transactions
    dc_pos_txn_vol            BIGINT,
    dc_pos_txn_val_lakh       DOUBLE PRECISION,
    dc_online_txn_vol         BIGINT,
    dc_online_txn_val_lakh    DOUBLE PRECISION,
    dc_other_txn_vol          BIGINT,
    dc_other_txn_val_lakh     DOUBLE PRECISION,
    dc_atm_withdraw_vol       BIGINT,
    dc_atm_withdraw_val_lakh  DOUBLE PRECISION,
    dc_pos_withdraw_vol       BIGINT,
    dc_pos_withdraw_val_lakh  DOUBLE PRECISION,
    dc_atm_txn_vol            BIGINT,
    dc_atm_txn_val_lakh       DOUBLE PRECISION,

    CONSTRAINT pk_master PRIMARY KEY (year, month, standardized_bank_name)
);

CREATE INDEX IF NOT EXISTS ix_master_ym       ON master_bank_statistics (year, month);
CREATE INDEX IF NOT EXISTS ix_master_bank     ON master_bank_statistics (standardized_bank_name);
CREATE INDEX IF NOT EXISTS ix_master_category ON master_bank_statistics (bank_category);
CREATE INDEX IF NOT EXISTS ix_master_date     ON master_bank_statistics (report_date);


-- =============================================================================
-- 2. kpi_summary
--    System-level and category-level monthly KPIs.
--    PK: (year, month, granularity, bank_category)
--    NULL coercion: bank_category = '' for granularity = 'system' rows
-- =============================================================================

CREATE TABLE IF NOT EXISTS kpi_summary (
    year          SMALLINT NOT NULL,
    month         SMALLINT NOT NULL,
    granularity   TEXT     NOT NULL,
    bank_category TEXT     NOT NULL,  -- '' for granularity='system'

    total_banks        INTEGER,
    total_atm          BIGINT,
    total_pos          BIGINT,
    total_credit_cards BIGINT,
    total_debit_cards  BIGINT,
    total_cards        BIGINT,
    cc_total_vol       BIGINT,
    dc_total_vol       BIGINT,
    total_txn_vol      BIGINT,
    cc_total_val_lakh  DOUBLE PRECISION,
    dc_total_val_lakh  DOUBLE PRECISION,
    total_txn_val_lakh DOUBLE PRECISION,
    atm_txn_vol        BIGINT,
    pos_txn_vol        BIGINT,
    pos_txn_val_lakh   DOUBLE PRECISION,

    CONSTRAINT pk_kpi PRIMARY KEY (year, month, granularity, bank_category)
);

CREATE INDEX IF NOT EXISTS ix_kpi_ym          ON kpi_summary (year, month);
CREATE INDEX IF NOT EXISTS ix_kpi_granularity ON kpi_summary (granularity);


-- =============================================================================
-- 3. market_share
--    Per-bank market share percentages for each reporting month.
--    PK: (year, month, standardized_bank_name)
--    All share columns are expressed as percentages (0–100).
-- =============================================================================

CREATE TABLE IF NOT EXISTS market_share (
    year                   SMALLINT NOT NULL,
    month                  SMALLINT NOT NULL,
    standardized_bank_name TEXT     NOT NULL,

    bank_category         TEXT,
    atm_share_pct         DOUBLE PRECISION,
    pos_share_pct         DOUBLE PRECISION,
    credit_card_share_pct DOUBLE PRECISION,
    debit_card_share_pct  DOUBLE PRECISION,
    total_card_share_pct  DOUBLE PRECISION,
    txn_vol_share_pct     DOUBLE PRECISION,
    txn_val_share_pct     DOUBLE PRECISION,
    atm_txn_vol_share_pct DOUBLE PRECISION,
    pos_txn_vol_share_pct DOUBLE PRECISION,

    CONSTRAINT pk_market_share PRIMARY KEY (year, month, standardized_bank_name)
);

CREATE INDEX IF NOT EXISTS ix_ms_ym       ON market_share (year, month);
CREATE INDEX IF NOT EXISTS ix_ms_bank     ON market_share (standardized_bank_name);
CREATE INDEX IF NOT EXISTS ix_ms_category ON market_share (bank_category);


-- =============================================================================
-- 4. growth_periodic
--    Month-on-Month %, Year-on-Year %, and rolling-3 averages per bank/month.
--    Source: growth_metrics.parquet (growth_type = 'periodic').
--    PK: (year, month, standardized_bank_name)
-- =============================================================================

CREATE TABLE IF NOT EXISTS growth_periodic (
    year                   SMALLINT NOT NULL,
    month                  SMALLINT NOT NULL,
    standardized_bank_name TEXT     NOT NULL,

    bank_category TEXT,

    -- Raw metric values
    total_atm          BIGINT,
    total_pos          BIGINT,
    credit_cards       BIGINT,
    debit_cards        BIGINT,
    total_cards        BIGINT,
    cc_total_vol       BIGINT,
    dc_total_vol       BIGINT,
    total_txn_vol      BIGINT,
    cc_total_val_lakh  DOUBLE PRECISION,
    dc_total_val_lakh  DOUBLE PRECISION,
    total_txn_val_lakh DOUBLE PRECISION,

    -- Rolling 3-month averages
    total_atm_roll3          DOUBLE PRECISION,
    total_pos_roll3          DOUBLE PRECISION,
    credit_cards_roll3       DOUBLE PRECISION,
    debit_cards_roll3        DOUBLE PRECISION,
    total_cards_roll3        DOUBLE PRECISION,
    cc_total_vol_roll3       DOUBLE PRECISION,
    dc_total_vol_roll3       DOUBLE PRECISION,
    total_txn_vol_roll3      DOUBLE PRECISION,
    cc_total_val_lakh_roll3  DOUBLE PRECISION,
    dc_total_val_lakh_roll3  DOUBLE PRECISION,
    total_txn_val_lakh_roll3 DOUBLE PRECISION,

    -- Month-on-Month % change
    total_atm_mom_pct          DOUBLE PRECISION,
    total_pos_mom_pct          DOUBLE PRECISION,
    credit_cards_mom_pct       DOUBLE PRECISION,
    debit_cards_mom_pct        DOUBLE PRECISION,
    total_cards_mom_pct        DOUBLE PRECISION,
    cc_total_vol_mom_pct       DOUBLE PRECISION,
    dc_total_vol_mom_pct       DOUBLE PRECISION,
    total_txn_vol_mom_pct      DOUBLE PRECISION,
    cc_total_val_lakh_mom_pct  DOUBLE PRECISION,
    dc_total_val_lakh_mom_pct  DOUBLE PRECISION,
    total_txn_val_lakh_mom_pct DOUBLE PRECISION,

    -- Year-on-Year % change
    total_atm_yoy_pct          DOUBLE PRECISION,
    total_pos_yoy_pct          DOUBLE PRECISION,
    credit_cards_yoy_pct       DOUBLE PRECISION,
    debit_cards_yoy_pct        DOUBLE PRECISION,
    total_cards_yoy_pct        DOUBLE PRECISION,
    cc_total_vol_yoy_pct       DOUBLE PRECISION,
    dc_total_vol_yoy_pct       DOUBLE PRECISION,
    total_txn_vol_yoy_pct      DOUBLE PRECISION,
    cc_total_val_lakh_yoy_pct  DOUBLE PRECISION,
    dc_total_val_lakh_yoy_pct  DOUBLE PRECISION,
    total_txn_val_lakh_yoy_pct DOUBLE PRECISION,

    CONSTRAINT pk_growth_periodic PRIMARY KEY (year, month, standardized_bank_name)
);

CREATE INDEX IF NOT EXISTS ix_gp_ym       ON growth_periodic (year, month);
CREATE INDEX IF NOT EXISTS ix_gp_bank     ON growth_periodic (standardized_bank_name);
CREATE INDEX IF NOT EXISTS ix_gp_category ON growth_periodic (bank_category);


-- =============================================================================
-- 5. growth_cagr
--    Compound Annual Growth Rate per bank per metric.
--    Source: growth_metrics.parquet (growth_type = 'cagr').
--    PK: (standardized_bank_name, metric)
-- =============================================================================

CREATE TABLE IF NOT EXISTS growth_cagr (
    standardized_bank_name TEXT NOT NULL,
    metric                 TEXT NOT NULL,

    first_ym      TEXT,            -- e.g. '2022-01'
    last_ym       TEXT,
    years_elapsed DOUBLE PRECISION,
    cagr_pct      DOUBLE PRECISION,

    CONSTRAINT pk_growth_cagr PRIMARY KEY (standardized_bank_name, metric)
);

CREATE INDEX IF NOT EXISTS ix_cagr_metric ON growth_cagr (metric);


-- =============================================================================
-- 6. productivity
--    Per-terminal and per-card productivity ratios per bank per month.
--    PK: (year, month, standardized_bank_name)
-- =============================================================================

CREATE TABLE IF NOT EXISTS productivity (
    year                   SMALLINT NOT NULL,
    month                  SMALLINT NOT NULL,
    standardized_bank_name TEXT     NOT NULL,

    bank_category        TEXT,
    txn_per_atm          DOUBLE PRECISION,
    txn_per_pos          DOUBLE PRECISION,
    cc_txn_per_atm       DOUBLE PRECISION,
    dc_txn_per_atm       DOUBLE PRECISION,
    cc_txn_per_pos       DOUBLE PRECISION,
    dc_txn_per_pos       DOUBLE PRECISION,
    cards_per_atm        DOUBLE PRECISION,
    cards_per_pos        DOUBLE PRECISION,
    credit_cards_per_atm DOUBLE PRECISION,
    debit_cards_per_atm  DOUBLE PRECISION,
    avg_txn_val_lakh     DOUBLE PRECISION,
    avg_cc_txn_val_lakh  DOUBLE PRECISION,
    avg_dc_txn_val_lakh  DOUBLE PRECISION,
    avg_pos_txn_val_lakh DOUBLE PRECISION,

    CONSTRAINT pk_productivity PRIMARY KEY (year, month, standardized_bank_name)
);

CREATE INDEX IF NOT EXISTS ix_prod_ym       ON productivity (year, month);
CREATE INDEX IF NOT EXISTS ix_prod_bank     ON productivity (standardized_bank_name);
CREATE INDEX IF NOT EXISTS ix_prod_category ON productivity (bank_category);


-- =============================================================================
-- 7. rankings
--    Bank rankings — top/bottom N, latest snapshot, and fastest-growing.
--    PK: (ranking_type, rank_type, year, month, metric, rank)
--    NULL coercion: rank_type = '' for ranking_type = 'fastest_growing' rows
-- =============================================================================

CREATE TABLE IF NOT EXISTS rankings (
    ranking_type            TEXT     NOT NULL,
    rank_type               TEXT     NOT NULL,  -- '' for fastest_growing
    year                    SMALLINT NOT NULL,
    month                   SMALLINT NOT NULL,
    metric                  TEXT     NOT NULL,
    rank                    SMALLINT NOT NULL,

    standardized_bank_name  TEXT,
    bank_category           TEXT,
    value                   DOUBLE PRECISION,
    yoy_pct                 DOUBLE PRECISION,

    CONSTRAINT pk_rankings PRIMARY KEY (ranking_type, rank_type, year, month, metric, rank)
);

CREATE INDEX IF NOT EXISTS ix_rank_ym        ON rankings (year, month);
CREATE INDEX IF NOT EXISTS ix_rank_metric    ON rankings (metric);
CREATE INDEX IF NOT EXISTS ix_rank_type      ON rankings (ranking_type);
CREATE INDEX IF NOT EXISTS ix_rank_rank_type ON rankings (rank_type);
CREATE INDEX IF NOT EXISTS ix_rank_bank      ON rankings (standardized_bank_name);


-- =============================================================================
-- 8. trend_data
--    Long-format tidy time series — system, category, and bank scopes.
--    PK: (scope, year, month, metric, standardized_bank_name, bank_category)
--    NULL coercion:
--      standardized_bank_name = '' for scope IN ('system', 'category')
--      bank_category          = '' for scope IN ('system', 'bank')
-- =============================================================================

CREATE TABLE IF NOT EXISTS trend_data (
    scope                  TEXT     NOT NULL,
    year                   SMALLINT NOT NULL,
    month                  SMALLINT NOT NULL,
    metric                 TEXT     NOT NULL,
    standardized_bank_name TEXT     NOT NULL,  -- '' for system/category scope
    bank_category          TEXT     NOT NULL,  -- '' for system/bank scope

    report_date DATE,
    value       DOUBLE PRECISION,

    CONSTRAINT pk_trend_data PRIMARY KEY
        (scope, year, month, metric, standardized_bank_name, bank_category)
);

CREATE INDEX IF NOT EXISTS ix_trend_ym           ON trend_data (year, month);
CREATE INDEX IF NOT EXISTS ix_trend_scope_metric ON trend_data (scope, metric);
CREATE INDEX IF NOT EXISTS ix_trend_bank         ON trend_data (standardized_bank_name);
CREATE INDEX IF NOT EXISTS ix_trend_metric       ON trend_data (metric);
