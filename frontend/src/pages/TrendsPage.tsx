import { useState } from 'react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts';
import PageHeader from '../components/PageHeader';
import DataTable from '../components/DataTable';
import Spinner from '../components/Spinner';
import ErrorAlert from '../components/ErrorAlert';
import { useTrends } from '../api/hooks';
import { fmt, monthLabel } from '../utils/format';
import type { Column } from '../components/DataTable';
import type { TrendRow } from '../types/api';

const METRICS = [
  { value: 'total_txn_vol', label: 'Transaction Volume' },
  { value: 'total_txn_val_lakh', label: 'Transaction Value' },
  { value: 'total_cards', label: 'Total Cards' },
  { value: 'total_atm', label: 'ATMs' },
  { value: 'total_pos', label: 'POS Terminals' },
  { value: 'cc_total_vol', label: 'CC Volume' },
  { value: 'dc_total_vol', label: 'DC Volume' },
];

const CATEGORIES = [
  'Public Sector',
  'Private Sector',
  'Foreign',
  'Small Finance Bank',
  'Payments Bank',
  'Regional Rural Bank',
];

const LINE_COLORS = ['#3b82f6', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#06b6d4', '#f97316'];

type Scope = 'system' | 'category' | 'bank';

export default function TrendsPage() {
  const [scope, setScope] = useState<Scope>('system');
  const [metric, setMetric] = useState('total_txn_vol');
  const [bank, setBank] = useState('');
  const [category, setCategory] = useState('');

  const { data, isLoading, error } = useTrends({
    scope,
    metric,
    bank: scope === 'bank' && bank ? bank : undefined,
    category: scope === 'category' && category ? category : undefined,
    limit: 200,
  });

  const rows: TrendRow[] = (data?.data ?? [])
    .slice()
    .sort((a, b) => a.year * 100 + a.month - (b.year * 100 + b.month));

  // Build chart data
  let chartData: Record<string, unknown>[] = [];

  if (scope === 'system') {
    chartData = rows.map(r => ({
      label: monthLabel(r.year, r.month),
      value: r.value ?? 0,
    }));
  } else if (scope === 'category') {
    // Group by year+month, with each category as a key
    const byPeriod = new Map<string, Record<string, unknown>>();
    for (const r of rows) {
      const key = `${r.year}-${String(r.month).padStart(2, '0')}`;
      if (!byPeriod.has(key)) {
        byPeriod.set(key, { label: monthLabel(r.year, r.month) });
      }
      const entry = byPeriod.get(key)!;
      entry[r.bank_category || 'Unknown'] = r.value ?? 0;
    }
    chartData = Array.from(byPeriod.values());
  } else if (scope === 'bank') {
    // Group by year+month
    const byPeriod = new Map<string, Record<string, unknown>>();
    for (const r of rows) {
      const key = `${r.year}-${String(r.month).padStart(2, '0')}`;
      if (!byPeriod.has(key)) {
        byPeriod.set(key, { label: monthLabel(r.year, r.month) });
      }
      const entry = byPeriod.get(key)!;
      entry[r.standardized_bank_name || 'Bank'] = r.value ?? 0;
    }
    chartData = Array.from(byPeriod.values());
  }

  // Determine series keys
  const seriesKeys: string[] =
    scope === 'system'
      ? ['value']
      : Array.from(
          new Set(rows.map(r =>
            scope === 'category' ? (r.bank_category || 'Unknown') : (r.standardized_bank_name || 'Bank')
          ))
        );

  const tableColumns: Column[] = [
    { key: 'scope', label: 'Scope' },
    { key: 'standardized_bank_name', label: 'Bank / Category' },
    { key: 'year', label: 'Year', align: 'right' },
    { key: 'month', label: 'Month', align: 'right' },
    { key: 'metric', label: 'Metric' },
    {
      key: 'value',
      label: 'Value',
      align: 'right',
      render: row => fmt(row['value'] as number),
    },
  ];

  const metricLabel = METRICS.find(m => m.value === metric)?.label ?? metric;

  return (
    <div>
      <PageHeader title="Trends" subtitle="Time-series trends across system, categories, and banks" />

      {/* Controls */}
      <div className="flex flex-wrap items-center gap-4 mb-5 p-4 bg-white border border-slate-200 rounded-xl shadow-sm">
        {/* Scope selector */}
        <div className="flex gap-1 bg-slate-100 rounded-lg p-1">
          {(['system', 'category', 'bank'] as Scope[]).map(s => (
            <button
              key={s}
              className={`px-4 py-1.5 rounded-md text-sm font-medium capitalize transition-colors ${
                scope === s
                  ? 'bg-white text-slate-900 shadow-sm'
                  : 'text-slate-500 hover:text-slate-700'
              }`}
              onClick={() => setScope(s)}
            >
              {s.charAt(0).toUpperCase() + s.slice(1)}
            </button>
          ))}
        </div>

        {/* Metric */}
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

        {/* Bank search */}
        {scope === 'bank' && (
          <label className="flex items-center gap-2 text-sm text-slate-600">
            <span className="font-medium">Bank</span>
            <input
              type="text"
              placeholder="Search bank..."
              className="border border-slate-200 rounded-lg px-3 py-1.5 text-sm bg-white text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-300 w-52"
              value={bank}
              onChange={e => setBank(e.target.value)}
            />
          </label>
        )}

        {/* Category */}
        {scope === 'category' && (
          <label className="flex items-center gap-2 text-sm text-slate-600">
            <span className="font-medium">Category</span>
            <select
              className="border border-slate-200 rounded-lg px-3 py-1.5 text-sm bg-white text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-300"
              value={category}
              onChange={e => setCategory(e.target.value)}
            >
              <option value="">All Categories</option>
              {CATEGORIES.map(c => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </label>
        )}
      </div>

      {isLoading && <Spinner />}
      {error && <ErrorAlert message={String(error)} />}

      {!isLoading && chartData.length > 0 && (
        <div className="bg-white border border-slate-200 rounded-xl shadow-sm p-5 mb-6">
          <h2 className="text-sm font-semibold text-slate-700 mb-4">
            {metricLabel} — {scope.charAt(0).toUpperCase() + scope.slice(1)} Trend
          </h2>
          <ResponsiveContainer width="100%" height={400}>
            <LineChart data={chartData} margin={{ top: 5, right: 20, left: 10, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis
                dataKey="label"
                stroke="#94a3b8"
                tick={{ fontSize: 11 }}
                interval="preserveStartEnd"
              />
              <YAxis
                stroke="#94a3b8"
                tick={{ fontSize: 11 }}
                tickFormatter={v => fmt(v)}
                width={70}
              />
              <Tooltip
                formatter={(v: unknown, name: unknown) => [fmt(v as number), String(name)]}
                labelFormatter={l => String(l)}
                contentStyle={{
                  borderRadius: '8px',
                  border: '1px solid #e2e8f0',
                  boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1)',
                }}
              />
              {seriesKeys.length > 1 && <Legend />}
              {seriesKeys.map((key, idx) => (
                <Line
                  key={key}
                  type="monotone"
                  dataKey={key}
                  name={key}
                  stroke={LINE_COLORS[idx % LINE_COLORS.length]}
                  strokeWidth={2}
                  dot={false}
                  activeDot={{ r: 4 }}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}

      {!isLoading && rows.length > 0 && (
        <DataTable
          columns={tableColumns}
          rows={rows as unknown as Record<string, unknown>[]}
        />
      )}

      {!isLoading && rows.length === 0 && (
        <div className="text-center py-16 text-slate-400">
          No trend data available for the selected filters.
        </div>
      )}
    </div>
  );
}
