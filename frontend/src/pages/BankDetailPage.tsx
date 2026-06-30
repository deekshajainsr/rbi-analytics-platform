import { useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
} from 'recharts';
import { ArrowLeft, Activity, CreditCard, ShoppingCart } from 'lucide-react';
import PageHeader from '../components/PageHeader';
import FilterBar from '../components/FilterBar';
import MetricCard from '../components/MetricCard';
import DataTable from '../components/DataTable';
import Spinner from '../components/Spinner';
import ErrorAlert from '../components/ErrorAlert';
import { useBank } from '../api/hooks';
import { fmt, fmtLakh, monthLabel } from '../utils/format';
import type { Column } from '../components/DataTable';

export default function BankDetailPage() {
  const { bankName } = useParams<{ bankName: string }>();
  const navigate = useNavigate();
  const decoded = decodeURIComponent(bankName ?? '');

  const [year, setYear] = useState<number | undefined>(undefined);
  const [month, setMonth] = useState<number | undefined>(undefined);

  const { data, isLoading, error } = useBank(decoded, {
    year,
    month,
    limit: 60,
  });

  const rows = (data?.data ?? []).sort(
    (a, b) => a.year * 100 + a.month - (b.year * 100 + b.month)
  );

  const latest = rows[rows.length - 1];

  const chartData = rows.map(r => ({
    label: monthLabel(r.year, r.month),
    txn_vol: r.total_txn_vol ?? 0,
  }));

  const columns: Column[] = [
    { key: 'period', label: 'Period', render: row => monthLabel(Number(row['year']), Number(row['month'])) },
    { key: 'total_txn_vol', label: 'Txn Volume', align: 'right', render: row => fmt(row['total_txn_vol'] as number) },
    { key: 'total_txn_val_lakh', label: 'Txn Value', align: 'right', render: row => fmtLakh(row['total_txn_val_lakh'] as number) },
    { key: 'total_credit_cards', label: 'Credit Cards', align: 'right', render: row => fmt(row['total_credit_cards'] as number) },
    { key: 'total_debit_cards', label: 'Debit Cards', align: 'right', render: row => fmt(row['total_debit_cards'] as number) },
    { key: 'total_atm', label: 'ATMs', align: 'right', render: row => fmt(row['total_atm'] as number) },
    { key: 'total_pos', label: 'POS', align: 'right', render: row => fmt(row['total_pos'] as number) },
  ];

  return (
    <div>
      <button
        className="flex items-center gap-2 text-sm text-slate-500 hover:text-slate-800 mb-4 transition-colors"
        onClick={() => navigate('/banks')}
      >
        <ArrowLeft size={16} />
        Back to Banks
      </button>

      <PageHeader title={decoded} subtitle="Bank-level payment statistics" />

      <FilterBar
        year={year}
        onYearChange={setYear}
        month={month}
        onMonthChange={setMonth}
      />

      {isLoading && <Spinner />}
      {error && <ErrorAlert message={String(error)} />}

      {!isLoading && latest && (
        <div className="grid grid-cols-4 gap-4 mb-6">
          <MetricCard
            title="Transaction Volume"
            value={fmt(latest.total_txn_vol)}
            subtitle={monthLabel(latest.year, latest.month)}
            icon={<Activity size={18} />}
            color="blue"
          />
          <MetricCard
            title="Credit Cards"
            value={fmt(latest.total_credit_cards)}
            subtitle="Total issued"
            icon={<CreditCard size={18} />}
            color="emerald"
          />
          <MetricCard
            title="Debit Cards"
            value={fmt(latest.total_debit_cards)}
            subtitle="Total issued"
            icon={<CreditCard size={18} />}
            color="violet"
          />
          <MetricCard
            title="POS Terminals"
            value={fmt(latest.total_pos)}
            subtitle="Active terminals"
            icon={<ShoppingCart size={18} />}
            color="amber"
          />
        </div>
      )}

      {!isLoading && chartData.length > 0 && (
        <div className="bg-white border border-slate-200 rounded-xl shadow-sm p-5 mb-6">
          <h2 className="text-sm font-semibold text-slate-700 mb-4">Transaction Volume Trend</h2>
          <ResponsiveContainer width="100%" height={300}>
            <LineChart data={chartData} margin={{ top: 5, right: 20, left: 10, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="label" stroke="#94a3b8" tick={{ fontSize: 11 }} interval="preserveStartEnd" />
              <YAxis stroke="#94a3b8" tick={{ fontSize: 11 }} tickFormatter={v => fmt(v)} />
              <Tooltip
                formatter={(v: unknown) => [fmt(v as number), 'Txn Volume']}
                contentStyle={{ borderRadius: '8px', border: '1px solid #e2e8f0', boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1)' }}
              />
              <Line type="monotone" dataKey="txn_vol" stroke="#3b82f6" strokeWidth={2} dot={false} activeDot={{ r: 4 }} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}

      {!isLoading && (
        <DataTable
          columns={columns}
          rows={rows as unknown as Record<string, unknown>[]}
        />
      )}
    </div>
  );
}
