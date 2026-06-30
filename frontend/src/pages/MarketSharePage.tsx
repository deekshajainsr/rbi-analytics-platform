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
import { useMarketShare } from '../api/hooks';
import { fmtPct } from '../utils/format';
import type { Column } from '../components/DataTable';
import type { MarketShareRow } from '../types/api';

const CATEGORIES = [
  'Public Sector',
  'Private Sector',
  'Foreign',
  'Small Finance Bank',
  'Payments Bank',
  'Regional Rural Bank',
];

export default function MarketSharePage() {
  const [year, setYear] = useState<number | undefined>(2026);
  const [month, setMonth] = useState<number | undefined>(5);
  const [category, setCategory] = useState<string | undefined>(undefined);

  const { data, isLoading, error } = useMarketShare({
    year,
    month,
    category,
    limit: 100,
    sort: '-txn_vol_share_pct',
  });

  const rows: MarketShareRow[] = (data?.data ?? [])
    .slice()
    .sort((a, b) => (b.txn_vol_share_pct ?? 0) - (a.txn_vol_share_pct ?? 0));

  const top15 = rows.slice(0, 15).map(r => ({
    name: r.standardized_bank_name.replace(' Bank', '').slice(0, 20),
    txn_vol: r.txn_vol_share_pct ?? 0,
    credit_card: r.credit_card_share_pct ?? 0,
    debit_card: r.debit_card_share_pct ?? 0,
  }));

  const columns: Column[] = [
    {
      key: 'standardized_bank_name',
      label: 'Bank',
      render: row => <span className="font-medium">{String(row['standardized_bank_name'] ?? '—')}</span>,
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
      key: 'txn_vol_share_pct',
      label: 'Txn Volume %',
      align: 'right',
      render: row => <span className="font-semibold">{fmtPct(row['txn_vol_share_pct'] as number)}</span>,
    },
    {
      key: 'credit_card_share_pct',
      label: 'Credit Card %',
      align: 'right',
      render: row => fmtPct(row['credit_card_share_pct'] as number),
    },
    {
      key: 'debit_card_share_pct',
      label: 'Debit Card %',
      align: 'right',
      render: row => fmtPct(row['debit_card_share_pct'] as number),
    },
    {
      key: 'atm_share_pct',
      label: 'ATM %',
      align: 'right',
      render: row => fmtPct(row['atm_share_pct'] as number),
    },
  ];

  return (
    <div>
      <PageHeader title="Market Share" subtitle="Bank-wise share of payment infrastructure" />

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

      {!isLoading && (
        <>
          <div className="bg-white border border-slate-200 rounded-xl shadow-sm p-5 mb-6">
            <h2 className="text-sm font-semibold text-slate-700 mb-4">
              Top 15 Banks — Transaction Volume Market Share
            </h2>
            <ResponsiveContainer width="100%" height={400}>
              <BarChart
                data={top15}
                layout="vertical"
                margin={{ top: 5, right: 30, left: 130, bottom: 5 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
                <XAxis type="number" stroke="#94a3b8" tick={{ fontSize: 11 }} tickFormatter={v => `${v}%`} />
                <YAxis type="category" dataKey="name" stroke="#94a3b8" tick={{ fontSize: 11 }} width={125} />
                <Tooltip
                  formatter={(v: unknown) => [`${(v as number).toFixed(2)}%`]}
                  contentStyle={{ borderRadius: '8px', border: '1px solid #e2e8f0', boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1)' }}
                />
                <Bar dataKey="txn_vol" name="Txn Vol %" fill="#3b82f6" radius={[0, 4, 4, 0]} />
                <Bar dataKey="credit_card" name="Credit Card %" fill="#10b981" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>

          <DataTable
            columns={columns}
            rows={rows as unknown as Record<string, unknown>[]}
          />
        </>
      )}
    </div>
  );
}
