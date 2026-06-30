export interface Page<T> {
  data: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface HealthResponse {
  status: string;
  database: string;
  tables: Record<string, number>;
}

export interface BankSummary {
  standardized_bank_name: string;
  bank_name: string | null;
  bank_category: string | null;
}

export interface BankRow {
  year: number;
  month: number;
  standardized_bank_name: string;
  bank_category: string | null;
  total_atm: number | null;
  total_pos: number | null;
  total_credit_cards: number | null;
  total_debit_cards: number | null;
  total_cards: number | null;
  total_txn_vol: number | null;
  total_txn_val_lakh: number | null;
  cc_total_vol: number | null;
  dc_total_vol: number | null;
}

export interface KpiRow {
  year: number;
  month: number;
  granularity: string;
  bank_category: string;
  total_banks: number | null;
  total_atm: number | null;
  total_pos: number | null;
  total_credit_cards: number | null;
  total_debit_cards: number | null;
  total_cards: number | null;
  total_txn_vol: number | null;
  total_txn_val_lakh: number | null;
  cc_total_vol: number | null;
  dc_total_vol: number | null;
}

export interface MarketShareRow {
  year: number;
  month: number;
  standardized_bank_name: string;
  bank_category: string | null;
  atm_share_pct: number | null;
  pos_share_pct: number | null;
  credit_card_share_pct: number | null;
  debit_card_share_pct: number | null;
  total_card_share_pct: number | null;
  txn_vol_share_pct: number | null;
  txn_val_share_pct: number | null;
}

export interface GrowthPeriodicRow {
  year: number;
  month: number;
  standardized_bank_name: string;
  bank_category: string | null;
  total_txn_vol: number | null;
  total_txn_val_lakh: number | null;
  total_txn_vol_mom_pct: number | null;
  total_txn_vol_yoy_pct: number | null;
  total_txn_val_lakh_mom_pct: number | null;
  total_txn_val_lakh_yoy_pct: number | null;
  credit_cards: number | null;
  debit_cards: number | null;
  credit_cards_mom_pct: number | null;
  credit_cards_yoy_pct: number | null;
  total_atm: number | null;
  total_pos: number | null;
}

export interface GrowthCagrRow {
  standardized_bank_name: string;
  metric: string;
  first_ym: string | null;
  last_ym: string | null;
  years_elapsed: number | null;
  cagr_pct: number | null;
}

export interface ProductivityRow {
  year: number;
  month: number;
  standardized_bank_name: string;
  bank_category: string | null;
  txn_per_atm: number | null;
  txn_per_pos: number | null;
  cards_per_atm: number | null;
  cards_per_pos: number | null;
  avg_txn_val_lakh: number | null;
  avg_cc_txn_val_lakh: number | null;
  avg_dc_txn_val_lakh: number | null;
  avg_pos_txn_val_lakh: number | null;
}

export interface RankingRow {
  ranking_type: string;
  rank_type: string;
  year: number;
  month: number;
  metric: string;
  rank: number;
  standardized_bank_name: string | null;
  bank_category: string | null;
  value: number | null;
  yoy_pct: number | null;
}

export interface TrendRow {
  scope: string;
  year: number;
  month: number;
  metric: string;
  standardized_bank_name: string;
  bank_category: string;
  report_date: string | null;
  value: number | null;
}
