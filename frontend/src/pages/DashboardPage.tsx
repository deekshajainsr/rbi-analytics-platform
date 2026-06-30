import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  PieChart,
  Pie,
  Cell,
  BarChart,
  Bar,
} from 'recharts';
import { Activity, CreditCard, Landmark, Building2 } from 'lucide-react';
import MetricCard from '../components/MetricCard';
import PageHeader from '../components/PageHeader';
import Spinner from '../components/Spinner';
import ErrorAlert from '../components/ErrorAlert';
import { useHealth, useKpi, useRankings } from '../api/hooks';
import { fmt, monthLabel } from '../utils/format';
import type { KpiRow } from '../types/api';

const PIE_COLORS = ['#3b82f6', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#06b6d4', '#f97316'];

export default function DashboardPage() {
  const { data: health, isLoading: hLoading, error: hError } = useHealth();
  const {
    data: kpiLatest,
    isLoading: kLatest,
    error: kLatestErr,
  } = useKpi({ granularity: 'system', year: 2026, month: 5, limit: 1 });
  const {
    data: kpiTrend,
    isLoading: kTrend,
    error: kTrendErr,
  } = useKpi({ granularity: 'system', limit: 60 });
  const {
    data: kpiCategory,
    isLoading: kCat,
    error: kCatErr,
  } = useKpi({ granularity: 'category', year: 2026, month: 5, limit: 20 });
  const {
    data: topBanks,
    isLoading: rLoading,
    error: rError,
  } = useRankings({
    ranking_type: 'latest',
    rank_type: 'top',
    metric: 'total_txn_vol',
    limit: 10,
  });

  const isLoading = hLoading || kLatest || kTrend || kCat || rLoading;
  const errors = [hError, kLatestErr, kTrendErr, kCatErr, rError].filter(Boolean);

  const latest: KpiRow | undefined = kpiLatest?.data[0];

  // Prepare trend chart data
  const trendData = (kpiTrend?.data ?? [])
    .filter(r => r.granularity === 'system')
    .sort((a, b) => a.year * 100 + a.month - (b.year * 100 + b.month))
    .map(r => ({
      label: monthLabel(r.year, r.month),
      value: r.total_txn_vol ?? 0,
    }));

  // Prepare category pie data
  const pieData = (kpiCategory?.data ?? [])
    .filter(r => r.bank_category && r.total_txn_vol)
    .map(r => ({
      name: r.bank_category,
      value: r.total_txn_vol ?? 0,
    }));

  // Prepare top banks bar data
  const barData = (topBanks?.data ?? [])
    .sort((a, b) => a.rank - b.rank)
    .map(r => ({
      name: (r.standardized_bank_name ?? '').replace(' Bank', '').slice(0, 18),
      value: r.value ?? 0,
    }));

  return (
    <div>
      <PageHeader title="Dashboard" subtitle="RBI Payment Systems Overview" />

      {isLoading && <Spinner />}
      {errors.map((err, i) => (
        <ErrorAlert key={i} message={String(err)} />
      ))}

      {!isLoading && (
        <>
          {/* KPI Cards */}
          <div className="grid grid-cols-4 gap-4 mb-6">
            <MetricCard
              title="Total Banks"
              value={health ? String(health.tables['master_bank_statistics'] ?? fmt(null)) : '—'}
              subtitle="Reporting banks"
              icon={<Building2 size={18} />}
              color="blue"
            />
            <MetricCard
              title="Transaction Volume"
              value={fmt(latest?.total_txn_vol)}
              subtitle="May 2026"
              icon={<Activity size={18} />}
              color="emerald"
            />
            <MetricCard
              title="Total Cards"
              value={fmt(latest?.total_cards)}
              subtitle="Credit + Debit"
              icon={<CreditCard size={18} />}
              color="violet"
            />
            <MetricCard
              title="Total ATMs"
              value={fmt(latest?.total_atm)}
              subtitle="Across all banks"
              icon={<Landmark size={18} />}
              color="amber"
            />
          </div>

          {/* Charts row */}
          <div className="grid grid-cols-3 gap-4 mb-6">
            {/* Transaction Volume Trend */}
            <div className="col-span-2 bg-white border border-slate-200 rounded-xl shadow-sm p-5">
              <h2 className="text-sm font-semibold text-slate-700 mb-4">
                System Transaction Volume (Monthly)
              </h2>
              <ResponsiveContainer width="100%" height={300}>
                <LineChart data={trendData} margin={{ top: 5, right: 20, left: 10, bottom: 5 }}>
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
                  />
                  <Tooltip
                    formatter={(v: unknown) => [fmt(v as number), 'Txn Volume']}
                    contentStyle={{
                      borderRadius: '8px',
                      border: '1px solid #e2e8f0',
                      boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1)',
                    }}
                  />
                  <Line
                    type="monotone"
                    dataKey="value"
                    stroke="#3b82f6"
                    strokeWidth={2}
                    dot={false}
                    activeDot={{ r: 4 }}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>

            {/* Category Pie */}
            <div className="col-span-1 bg-white border border-slate-200 rounded-xl shadow-sm p-5">
              <h2 className="text-sm font-semibold text-slate-700 mb-4">
                Txn Volume by Category (May 2026)
              </h2>
              <ResponsiveContainer width="100%" height={300}>
                <PieChart>
                  <Pie
                    data={pieData}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="45%"
                    outerRadius={90}
                    animationBegin={0}
                    label={({ name, percent }) =>
                      (percent ?? 0) >= 0.05
                        ? `${String(name ?? '').split(' ')[0]} ${((percent ?? 0) * 100).toFixed(0)}%`
                        : ''
                    }
                    labelLine={false}
                  >
                    {pieData.map((_, idx) => (
                      <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip
                    formatter={(v: unknown) => [fmt(v as number), 'Volume']}
                    contentStyle={{
                      borderRadius: '8px',
                      border: '1px solid #e2e8f0',
                      boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1)',
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Top 10 banks bar chart */}
          <div className="bg-white border border-slate-200 rounded-xl shadow-sm p-5">
            <h2 className="text-sm font-semibold text-slate-700 mb-4">
              Top 10 Banks by Transaction Volume (Latest)
            </h2>
            <ResponsiveContainer width="100%" height={350}>
              <BarChart
                data={barData}
                layout="vertical"
                margin={{ top: 5, right: 30, left: 100, bottom: 5 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
                <XAxis
                  type="number"
                  stroke="#94a3b8"
                  tick={{ fontSize: 11 }}
                  tickFormatter={v => fmt(v)}
                />
                <YAxis
                  type="category"
                  dataKey="name"
                  stroke="#94a3b8"
                  tick={{ fontSize: 11 }}
                  width={95}
                />
                <Tooltip
                  formatter={(v: unknown) => [fmt(v as number), 'Txn Volume']}
                  contentStyle={{
                    borderRadius: '8px',
                    border: '1px solid #e2e8f0',
                    boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1)',
                  }}
                />
                <Bar dataKey="value" fill="#3b82f6" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </>
      )}
    </div>
  );
}
