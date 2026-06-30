import { useState } from 'react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
} from 'recharts';
import PageHeader from '../components/PageHeader';
import FilterBar from '../components/FilterBar';
import DataTable from '../components/DataTable';
import Spinner from '../components/Spinner';
import ErrorAlert from '../components/ErrorAlert';
import { useGrowthPeriodic, useGrowthCagr } from '../api/hooks';
import { fmt, fmtPct, fmtLakh, pctColor } from '../utils/format';
import type { Column } from '../components/DataTable';
import type { GrowthPeriodicRow, GrowthCagrRow } from '../types/api';

const CATEGORIES = [
  'Public Sector',
  'Private Sector',
  'Foreign',
  'Small Finance Bank',
  'Payments Bank',
  'Regional Rural Bank',
];

const CAGR_METRICS = [
  { value: 'total_txn_vol', label: 'Transaction Volume' },
  { value: 'total_txn_val_lakh', label: 'Transaction Value' },
  { value: 'credit_cards', label: 'Credit Cards' },
  { value: 'debit_cards', label: 'Debit Cards' },
  { value: 'total_atm', label: 'ATMs' },
  { value: 'total_pos', label: 'POS Terminals' },
];

type Tab = 'mom' | 'yoy' | 'cagr';

export default function GrowthPage() {
  const [tab, setTab] = useState<Tab>('mom');
  const [year, setYear] = useState<number | undefined>(2026);
  const [month, setMonth] = useState<number | undefined>(5);
  const [category, setCategory] = useState<string | undefined>(undefined);
  const [cagrMetric, setCagrMetric] = useState('total_txn_vol');

  const periodicType = tab === 'mom' ? 'periodic' : tab === 'yoy' ? 'periodic' : undefined;

  const {
    data: periodicData,
    isLoading: pLoading,
    error: pError,
  } = useGrowthPeriodic({
    type: periodicType,
    year: tab !== 'cagr' ? year : undefined,
    month: tab !== 'cagr' ? month : undefined,
    category: tab !== 'cagr' ? category : undefined,
    limit: 100,
  });

  const {
    data: cagrData,
    isLoading: cLoading,
    error: cError,
  } = useGrowthCagr({
    metric: cagrMetric,
    limit: 100,
  });

  const periodicRows: GrowthPeriodicRow[] = (periodicData?.data ?? []) as GrowthPeriodicRow[];
  const cagrRows: GrowthCagrRow[] = (cagrData?.data ?? [])
    .slice()
    .sort((a, b) => ((b as GrowthCagrRow).cagr_pct ?? 0) - ((a as GrowthCagrRow).cagr_pct ?? 0)) as GrowthCagrRow[];

  const getMomPct = (r: GrowthPeriodicRow) => r.total_txn_vol_mom_pct ?? 0;
  const getYoyPct = (r: GrowthPeriodicRow) => r.total_txn_vol_yoy_pct ?? 0;
  const getPct = tab === 'mom' ? getMomPct : getYoyPct;

  const top10Bar = periodicRows
    .filter(r => getPct(r) > 0)
    .sort((a, b) => getPct(b) - getPct(a))
    .slice(0, 10)
    .map(r => ({
      name: r.standardized_bank_name.replace(' Bank', '').slice(0, 20),
      pct: getPct(r),
    }));

  const periodicColumns: Column[] = [
    {
      key: 'standardized_bank_name',
      label: 'Bank',
      render: row => <span className="font-medium text-sm">{String(row['standardized_bank_name'] ?? '—')}</span>,
    },
    { key: 'bank_category', label: 'Category', render: row => String(row['bank_category'] ?? '—') },
    {
      key: 'total_txn_vol',
      label: 'Txn Volume',
      align: 'right',
      render: row => fmt(row['total_txn_vol'] as number),
    },
    {
      key: tab === 'mom' ? 'total_txn_vol_mom_pct' : 'total_txn_vol_yoy_pct',
      label: tab === 'mom' ? 'Vol MoM %' : 'Vol YoY %',
      align: 'right',
      render: row => {
        const v = tab === 'mom'
          ? (row['total_txn_vol_mom_pct'] as number)
          : (row['total_txn_vol_yoy_pct'] as number);
        return <span className={pctColor(v)}>{fmtPct(v)}</span>;
      },
    },
    {
      key: tab === 'mom' ? 'total_txn_val_lakh_mom_pct' : 'total_txn_val_lakh_yoy_pct',
      label: tab === 'mom' ? 'Val MoM %' : 'Val YoY %',
      align: 'right',
      render: row => {
        const v = tab === 'mom'
          ? (row['total_txn_val_lakh_mom_pct'] as number)
          : (row['total_txn_val_lakh_yoy_pct'] as number);
        return <span className={pctColor(v)}>{fmtPct(v)}</span>;
      },
    },
    {
      key: 'total_txn_val_lakh',
      label: 'Txn Value',
      align: 'right',
      render: row => fmtLakh(row['total_txn_val_lakh'] as number),
    },
  ];

  const cagrColumns: Column[] = [
    {
      key: 'standardized_bank_name',
      label: 'Bank',
      render: row => <span className="font-medium text-sm">{String(row['standardized_bank_name'] ?? '—')}</span>,
    },
    { key: 'metric', label: 'Metric' },
    { key: 'first_ym', label: 'From', render: row => String(row['first_ym'] ?? '—') },
    { key: 'last_ym', label: 'To', render: row => String(row['last_ym'] ?? '—') },
    { key: 'years_elapsed', label: 'Years', align: 'right', render: row => String(row['years_elapsed'] ?? '—') },
    {
      key: 'cagr_pct',
      label: 'CAGR %',
      align: 'right',
      render: row => {
        const v = row['cagr_pct'] as number;
        return <span className={`font-semibold ${pctColor(v)}`}>{fmtPct(v)}</span>;
      },
    },
  ];

  const isLoading = tab === 'cagr' ? cLoading : pLoading;
  const fetchError = tab === 'cagr' ? cError : pError;

  return (
    <div>
      <PageHeader title="Growth Analysis" subtitle="MoM, YoY, and CAGR growth across banks" />

      {/* Tabs */}
      <div className="flex gap-1 mb-5 bg-slate-100 rounded-xl p-1 w-fit">
        {(['mom', 'yoy', 'cagr'] as Tab[]).map(t => (
          <button
            key={t}
            className={`px-5 py-2 rounded-lg text-sm font-medium transition-colors ${
              tab === t
                ? 'bg-white text-slate-900 shadow-sm'
                : 'text-slate-500 hover:text-slate-700'
            }`}
            onClick={() => setTab(t)}
          >
            {t === 'mom' ? 'MoM Growth' : t === 'yoy' ? 'YoY Growth' : 'CAGR'}
          </button>
        ))}
      </div>

      {tab !== 'cagr' ? (
        <>
          <FilterBar
            year={year}
            onYearChange={setYear}
            month={month}
            onMonthChange={setMonth}
            category={category}
            onCategoryChange={setCategory}
            categories={CATEGORIES}
          />

          {isLoading && <Spinner />}
          {fetchError && <ErrorAlert message={String(fetchError)} />}

          {!isLoading && top10Bar.length > 0 && (
            <div className="bg-white border border-slate-200 rounded-xl shadow-sm p-5 mb-6">
              <h2 className="text-sm font-semibold text-slate-700 mb-4">
                Top 10 Positive {tab === 'mom' ? 'MoM' : 'YoY'} Growth — Transaction Volume
              </h2>
              <ResponsiveContainer width="100%" height={320}>
                <BarChart
                  data={top10Bar}
                  layout="vertical"
                  margin={{ top: 5, right: 30, left: 130, bottom: 5 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
                  <XAxis type="number" stroke="#94a3b8" tick={{ fontSize: 11 }} tickFormatter={v => `${v}%`} />
                  <YAxis type="category" dataKey="name" stroke="#94a3b8" tick={{ fontSize: 11 }} width={125} />
                  <Tooltip
                    formatter={(v: unknown) => [`${(v as number).toFixed(2)}%`, 'Growth']}
                    contentStyle={{ borderRadius: '8px', border: '1px solid #e2e8f0', boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1)' }}
                  />
                  <Bar dataKey="pct" fill="#10b981" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}

          {!isLoading && (
            <DataTable
              columns={periodicColumns}
              rows={periodicRows as unknown as Record<string, unknown>[]}
            />
          )}
        </>
      ) : (
        <>
          <div className="flex items-center gap-3 mb-5 p-4 bg-white border border-slate-200 rounded-xl shadow-sm">
            <span className="text-sm font-medium text-slate-600">Metric</span>
            <select
              className="border border-slate-200 rounded-lg px-3 py-1.5 text-sm bg-white text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-300"
              value={cagrMetric}
              onChange={e => setCagrMetric(e.target.value)}
            >
              {CAGR_METRICS.map(m => (
                <option key={m.value} value={m.value}>{m.label}</option>
              ))}
            </select>
          </div>

          {isLoading && <Spinner />}
          {fetchError && <ErrorAlert message={String(fetchError)} />}

          {!isLoading && (
            <DataTable
              columns={cagrColumns}
              rows={cagrRows as unknown as Record<string, unknown>[]}
            />
          )}
        </>
      )}
    </div>
  );
}
