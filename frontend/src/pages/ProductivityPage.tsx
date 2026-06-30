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
import { Activity, Landmark, ShoppingCart, CreditCard } from 'lucide-react';
import PageHeader from '../components/PageHeader';
import FilterBar from '../components/FilterBar';
import MetricCard from '../components/MetricCard';
import DataTable from '../components/DataTable';
import Spinner from '../components/Spinner';
import ErrorAlert from '../components/ErrorAlert';
import { useProductivity } from '../api/hooks';
import { fmt, fmtLakh } from '../utils/format';
import type { Column } from '../components/DataTable';
import type { ProductivityRow } from '../types/api';

const CATEGORIES = [
  'Public Sector',
  'Private Sector',
  'Foreign',
  'Small Finance Bank',
  'Payments Bank',
  'Regional Rural Bank',
];

export default function ProductivityPage() {
  const [year, setYear] = useState<number | undefined>(2026);
  const [month, setMonth] = useState<number | undefined>(5);
  const [category, setCategory] = useState<string | undefined>(undefined);

  const { data, isLoading, error } = useProductivity({
    year,
    month,
    category,
    sort: '-txn_per_atm',
    limit: 100,
  });

  const rows: ProductivityRow[] = (data?.data ?? [])
    .slice()
    .sort((a, b) => (b.txn_per_atm ?? 0) - (a.txn_per_atm ?? 0));

  const topBank = rows[0];

  const top10Bar = rows.slice(0, 10).map(r => ({
    name: r.standardized_bank_name.replace(' Bank', '').slice(0, 18),
    txn_per_atm: r.txn_per_atm ?? 0,
    txn_per_pos: r.txn_per_pos ?? 0,
  }));

  const columns: Column[] = [
    {
      key: 'standardized_bank_name',
      label: 'Bank',
      render: row => <span className="font-medium text-sm">{String(row['standardized_bank_name'] ?? '—')}</span>,
    },
    {
      key: 'bank_category',
      label: 'Category',
      render: row => (
        <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs bg-blue-50 text-blue-700">
          {String(row['bank_category'] ?? '—')}
        </span>
      ),
    },
    {
      key: 'txn_per_atm',
      label: 'Txn / ATM',
      align: 'right',
      render: row => <span className="font-semibold">{fmt(row['txn_per_atm'] as number)}</span>,
    },
    {
      key: 'txn_per_pos',
      label: 'Txn / POS',
      align: 'right',
      render: row => fmt(row['txn_per_pos'] as number),
    },
    {
      key: 'cards_per_atm',
      label: 'Cards / ATM',
      align: 'right',
      render: row => fmt(row['cards_per_atm'] as number),
    },
    {
      key: 'avg_txn_val_lakh',
      label: 'Avg Txn Value',
      align: 'right',
      render: row => fmtLakh(row['avg_txn_val_lakh'] as number),
    },
    {
      key: 'avg_cc_txn_val_lakh',
      label: 'Avg CC Txn',
      align: 'right',
      render: row => fmtLakh(row['avg_cc_txn_val_lakh'] as number),
    },
  ];

  return (
    <div>
      <PageHeader title="Productivity" subtitle="Transaction efficiency and productivity metrics" />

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
      {error && <ErrorAlert message={String(error)} />}

      {!isLoading && topBank && (
        <div className="grid grid-cols-4 gap-4 mb-6">
          <MetricCard
            title="Best Txn / ATM"
            value={fmt(topBank.txn_per_atm)}
            subtitle={topBank.standardized_bank_name}
            icon={<Landmark size={18} />}
            color="blue"
          />
          <MetricCard
            title="Best Txn / POS"
            value={fmt(
              rows.slice().sort((a, b) => (b.txn_per_pos ?? 0) - (a.txn_per_pos ?? 0))[0]
                ?.txn_per_pos
            )}
            subtitle={
              rows.slice().sort((a, b) => (b.txn_per_pos ?? 0) - (a.txn_per_pos ?? 0))[0]
                ?.standardized_bank_name
            }
            icon={<ShoppingCart size={18} />}
            color="emerald"
          />
          <MetricCard
            title="Best Cards / ATM"
            value={fmt(
              rows.slice().sort((a, b) => (b.cards_per_atm ?? 0) - (a.cards_per_atm ?? 0))[0]
                ?.cards_per_atm
            )}
            subtitle={
              rows.slice().sort((a, b) => (b.cards_per_atm ?? 0) - (a.cards_per_atm ?? 0))[0]
                ?.standardized_bank_name
            }
            icon={<CreditCard size={18} />}
            color="violet"
          />
          <MetricCard
            title="Best Avg CC Txn"
            value={fmtLakh(
              rows.slice().sort((a, b) => (b.avg_cc_txn_val_lakh ?? 0) - (a.avg_cc_txn_val_lakh ?? 0))[0]
                ?.avg_cc_txn_val_lakh
            )}
            subtitle={
              rows.slice().sort((a, b) => (b.avg_cc_txn_val_lakh ?? 0) - (a.avg_cc_txn_val_lakh ?? 0))[0]
                ?.standardized_bank_name
            }
            icon={<Activity size={18} />}
            color="amber"
          />
        </div>
      )}

      {!isLoading && top10Bar.length > 0 && (
        <div className="bg-white border border-slate-200 rounded-xl shadow-sm p-5 mb-6">
          <h2 className="text-sm font-semibold text-slate-700 mb-4">
            Top 10 Banks — Transactions per ATM & POS
          </h2>
          <ResponsiveContainer width="100%" height={350}>
            <BarChart
              data={top10Bar}
              layout="vertical"
              margin={{ top: 5, right: 30, left: 120, bottom: 5 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
              <XAxis type="number" stroke="#94a3b8" tick={{ fontSize: 11 }} tickFormatter={v => fmt(v)} />
              <YAxis type="category" dataKey="name" stroke="#94a3b8" tick={{ fontSize: 11 }} width={115} />
              <Tooltip
                formatter={(v: unknown, name: unknown) => [fmt(v as number), (name as string) === 'txn_per_atm' ? 'Txn/ATM' : 'Txn/POS']}
                contentStyle={{ borderRadius: '8px', border: '1px solid #e2e8f0', boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1)' }}
              />
              <Bar dataKey="txn_per_atm" name="txn_per_atm" fill="#3b82f6" radius={[0, 4, 4, 0]} />
              <Bar dataKey="txn_per_pos" name="txn_per_pos" fill="#10b981" radius={[0, 4, 4, 0]} />
            </BarChart>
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
