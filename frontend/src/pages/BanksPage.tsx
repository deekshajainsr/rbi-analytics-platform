import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import PageHeader from '../components/PageHeader';
import FilterBar from '../components/FilterBar';
import DataTable from '../components/DataTable';
import Spinner from '../components/Spinner';
import ErrorAlert from '../components/ErrorAlert';
import { useBanks } from '../api/hooks';
import type { Column } from '../components/DataTable';

const CATEGORIES = [
  'Public Sector',
  'Private Sector',
  'Foreign',
  'Small Finance Bank',
  'Payments Bank',
  'Regional Rural Bank',
];

const LIMIT = 20;

export default function BanksPage() {
  const navigate = useNavigate();
  const [category, setCategory] = useState<string | undefined>(undefined);
  const [bankSearch, setBankSearch] = useState('');
  const [offset, setOffset] = useState(0);

  const { data, isLoading, error } = useBanks({
    category,
    bank: bankSearch || undefined,
    limit: LIMIT,
    offset,
  });

  const columns: Column[] = [
    {
      key: 'standardized_bank_name',
      label: 'Bank Name',
      render: row => (
        <span className="font-medium text-slate-800">
          {String(row['standardized_bank_name'] ?? '—')}
        </span>
      ),
    },
    {
      key: 'bank_category',
      label: 'Category',
      render: row => {
        const cat = String(row['bank_category'] ?? '');
        return cat ? (
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-blue-50 text-blue-700">
            {cat}
          </span>
        ) : (
          <span className="text-slate-400">—</span>
        );
      },
    },
  ];

  const total = data?.total ?? 0;
  const page = Math.floor(offset / LIMIT) + 1;
  const totalPages = Math.ceil(total / LIMIT);

  return (
    <div>
      <PageHeader title="Banks" subtitle="All banks reporting to RBI" />

      <FilterBar
        category={category}
        onCategoryChange={c => { setCategory(c); setOffset(0); }}
        categories={CATEGORIES}
        bankSearch={bankSearch}
        onBankSearchChange={s => { setBankSearch(s); setOffset(0); }}
      />

      {isLoading && <Spinner />}
      {error && <ErrorAlert message={String(error)} />}

      {!isLoading && data && (
        <>
          <p className="text-sm text-slate-500 mb-3">
            Showing {offset + 1}–{Math.min(offset + LIMIT, total)} of {total} banks
          </p>
          <DataTable
            columns={columns}
            rows={(data.data as unknown as Record<string, unknown>[]).map(row => ({
              ...row,
              _onClick: () =>
                navigate(
                  `/banks/${encodeURIComponent(String(row['standardized_bank_name'] ?? ''))}`
                ),
            }))}
            className="cursor-pointer"
          />
          {/* Override row clicks — wrap in a clickable table wrapper */}
          <div className="mt-3 hidden">
            {data.data.map(b => (
              <div
                key={b.standardized_bank_name}
                onClick={() =>
                  navigate(`/banks/${encodeURIComponent(b.standardized_bank_name)}`)
                }
              />
            ))}
          </div>

          {/* Pagination */}
          <div className="flex items-center justify-between mt-4">
            <button
              className="px-4 py-2 text-sm border border-slate-200 rounded-lg bg-white text-slate-600 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed"
              onClick={() => setOffset(o => Math.max(0, o - LIMIT))}
              disabled={offset === 0}
            >
              ← Previous
            </button>
            <span className="text-sm text-slate-500">
              Page {page} of {totalPages}
            </span>
            <button
              className="px-4 py-2 text-sm border border-slate-200 rounded-lg bg-white text-slate-600 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed"
              onClick={() => setOffset(o => o + LIMIT)}
              disabled={offset + LIMIT >= total}
            >
              Next →
            </button>
          </div>
        </>
      )}

      {/* Clickable rows overlay — re-render with click handlers */}
      {!isLoading && data && (
        <div className="mt-4">
          <p className="text-sm text-slate-500 mb-2">Click any bank to view detailed stats:</p>
          <div className="overflow-x-auto rounded-xl border border-slate-200">
            <table className="min-w-full text-sm">
              <thead className="bg-slate-50 border-b border-slate-200">
                <tr>
                  <th className="px-4 py-3 font-semibold text-slate-600 text-left">Bank Name</th>
                  <th className="px-4 py-3 font-semibold text-slate-600 text-left">Category</th>
                </tr>
              </thead>
              <tbody>
                {data.data.map((bank, i) => (
                  <tr
                    key={bank.standardized_bank_name}
                    className={`border-b border-slate-100 last:border-0 cursor-pointer ${
                      i % 2 === 0 ? 'bg-white' : 'bg-slate-50/50'
                    } hover:bg-blue-50/60 transition-colors`}
                    onClick={() =>
                      navigate(`/banks/${encodeURIComponent(bank.standardized_bank_name)}`)
                    }
                  >
                    <td className="px-4 py-2.5 font-medium text-slate-800">
                      {bank.standardized_bank_name}
                    </td>
                    <td className="px-4 py-2.5">
                      {bank.bank_category ? (
                        <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-blue-50 text-blue-700">
                          {bank.bank_category}
                        </span>
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
