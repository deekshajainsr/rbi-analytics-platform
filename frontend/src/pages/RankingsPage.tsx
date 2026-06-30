import { useState } from 'react';
import PageHeader from '../components/PageHeader';
import FilterBar from '../components/FilterBar';
import Spinner from '../components/Spinner';
import ErrorAlert from '../components/ErrorAlert';
import { useRankings } from '../api/hooks';
import { fmt, fmtPct, pctColor } from '../utils/format';
import type { RankingRow } from '../types/api';

const METRICS = [
  { value: 'total_txn_vol', label: 'Transaction Volume' },
  { value: 'total_txn_val_lakh', label: 'Transaction Value' },
  { value: 'credit_cards', label: 'Credit Cards' },
  { value: 'debit_cards', label: 'Debit Cards' },
  { value: 'total_atm', label: 'ATMs' },
  { value: 'total_pos', label: 'POS Terminals' },
];

type Tab = 'monthly_top' | 'monthly_bottom' | 'latest_top' | 'latest_bottom' | 'fastest';

const TABS: { id: Tab; label: string }[] = [
  { id: 'monthly_top', label: 'Monthly Top 10' },
  { id: 'monthly_bottom', label: 'Monthly Bottom 10' },
  { id: 'latest_top', label: 'Latest Top' },
  { id: 'latest_bottom', label: 'Latest Bottom' },
  { id: 'fastest', label: 'Fastest Growing' },
];

const BADGE_STYLES: Record<number, string> = {
  1: 'bg-yellow-400 text-yellow-900',
  2: 'bg-slate-300 text-slate-700',
  3: 'bg-amber-600 text-white',
};

function RankBadge({ rank }: { rank: number }) {
  const style = BADGE_STYLES[rank] ?? 'bg-slate-100 text-slate-600';
  return (
    <span className={`inline-flex items-center justify-center w-8 h-8 rounded-full text-xs font-bold ${style}`}>
      {rank}
    </span>
  );
}

function RankList({ rows }: { rows: RankingRow[] }) {
  if (rows.length === 0) return <p className="text-slate-400 text-sm text-center py-8">No data</p>;
  return (
    <div className="space-y-2">
      {rows.map((r, i) => (
        <div
          key={i}
          className="flex items-center gap-4 p-4 bg-white border border-slate-200 rounded-xl hover:bg-blue-50/30 transition-colors"
        >
          <RankBadge rank={r.rank} />
          <div className="flex-1 min-w-0">
            <p className="text-sm font-semibold text-slate-800 truncate">
              {r.standardized_bank_name ?? '—'}
            </p>
            {r.bank_category && (
              <p className="text-xs text-slate-500">{r.bank_category}</p>
            )}
          </div>
          <div className="text-right">
            <p className="text-sm font-bold text-slate-900">{fmt(r.value)}</p>
            {r.yoy_pct !== null && r.yoy_pct !== undefined && (
              <p className={`text-xs font-medium ${pctColor(r.yoy_pct)}`}>
                {fmtPct(r.yoy_pct)} YoY
              </p>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}

export default function RankingsPage() {
  const [tab, setTab] = useState<Tab>('monthly_top');
  const [year, setYear] = useState<number | undefined>(2026);
  const [month, setMonth] = useState<number | undefined>(5);
  const [metric, setMetric] = useState('total_txn_vol');

  const isMonthly = tab === 'monthly_top' || tab === 'monthly_bottom';
  const isLatest = tab === 'latest_top' || tab === 'latest_bottom';
  const isFastest = tab === 'fastest';

  const rankingType = isMonthly ? 'monthly' : isLatest ? 'latest' : 'fastest_growing';
  const rankType = tab.endsWith('bottom') ? 'bottom' : 'top';

  const { data, isLoading, error } = useRankings({
    ranking_type: rankingType,
    rank_type: rankType,
    year: isMonthly ? year : undefined,
    month: isMonthly ? month : undefined,
    metric: !isFastest ? metric : undefined,
    limit: 10,
  });

  const rows = data?.data ?? [];

  return (
    <div>
      <PageHeader title="Rankings" subtitle="Bank rankings by various metrics" />

      {/* Tab bar */}
      <div className="flex flex-wrap gap-1 mb-5 bg-slate-100 rounded-xl p-1 w-fit">
        {TABS.map(t => (
          <button
            key={t.id}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
              tab === t.id
                ? 'bg-white text-slate-900 shadow-sm'
                : 'text-slate-500 hover:text-slate-700'
            }`}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3 mb-5 p-4 bg-white border border-slate-200 rounded-xl shadow-sm">
        {!isFastest && (
          <>
            <label className="flex items-center gap-2 text-sm text-slate-600">
              <span className="font-medium">Metric</span>
              <select
                className="border border-slate-200 rounded-lg px-3 py-1.5 text-sm bg-white text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-300"
                value={metric}
                onChange={e => setMetric(e.target.value)}
              >
                {METRICS.map(m => (
                  <option key={m.value} value={m.value}>{m.label}</option>
                ))}
              </select>
            </label>
          </>
        )}
        {isMonthly && (
          <FilterBar
            year={year}
            onYearChange={setYear}
            month={month}
            onMonthChange={setMonth}
          />
        )}
      </div>

      {isLoading && <Spinner />}
      {error && <ErrorAlert message={String(error)} />}

      {!isLoading && (
        <RankList rows={rows as RankingRow[]} />
      )}
    </div>
  );
}
