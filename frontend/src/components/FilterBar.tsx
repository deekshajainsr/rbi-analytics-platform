import { type ReactNode } from 'react';

const MONTH_NAMES = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];

const YEARS = [2022, 2023, 2024, 2025, 2026];

interface FilterBarProps {
  year?: number;
  onYearChange?: (y: number | undefined) => void;
  month?: number;
  onMonthChange?: (m: number | undefined) => void;
  category?: string;
  onCategoryChange?: (c: string | undefined) => void;
  categories?: string[];
  bankSearch?: string;
  onBankSearchChange?: (s: string) => void;
  extra?: ReactNode;
}

export default function FilterBar({
  year,
  onYearChange,
  month,
  onMonthChange,
  category,
  onCategoryChange,
  categories = [],
  bankSearch,
  onBankSearchChange,
  extra,
}: FilterBarProps) {
  return (
    <div className="flex flex-wrap items-center gap-3 mb-5 p-4 bg-white border border-slate-200 rounded-xl shadow-sm">
      {onYearChange && (
        <label className="flex items-center gap-2 text-sm text-slate-600">
          <span className="font-medium w-8">Year</span>
          <select
            className="border border-slate-200 rounded-lg px-3 py-1.5 text-sm bg-white text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-300"
            value={year ?? ''}
            onChange={e => onYearChange(e.target.value ? Number(e.target.value) : undefined)}
          >
            <option value="">All</option>
            {YEARS.map(y => (
              <option key={y} value={y}>{y}</option>
            ))}
          </select>
        </label>
      )}

      {onMonthChange && (
        <label className="flex items-center gap-2 text-sm text-slate-600">
          <span className="font-medium w-12">Month</span>
          <select
            className="border border-slate-200 rounded-lg px-3 py-1.5 text-sm bg-white text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-300"
            value={month ?? ''}
            onChange={e => onMonthChange(e.target.value ? Number(e.target.value) : undefined)}
          >
            <option value="">All</option>
            {MONTH_NAMES.map((name, i) => (
              <option key={i + 1} value={i + 1}>{name}</option>
            ))}
          </select>
        </label>
      )}

      {onCategoryChange && (
        <label className="flex items-center gap-2 text-sm text-slate-600">
          <span className="font-medium w-16">Category</span>
          <select
            className="border border-slate-200 rounded-lg px-3 py-1.5 text-sm bg-white text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-300"
            value={category ?? ''}
            onChange={e => onCategoryChange(e.target.value || undefined)}
          >
            <option value="">All</option>
            {categories.map(c => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
        </label>
      )}

      {onBankSearchChange && (
        <label className="flex items-center gap-2 text-sm text-slate-600">
          <span className="font-medium w-10">Bank</span>
          <input
            type="text"
            placeholder="Search bank..."
            className="border border-slate-200 rounded-lg px-3 py-1.5 text-sm bg-white text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-300 w-48"
            value={bankSearch ?? ''}
            onChange={e => onBankSearchChange(e.target.value)}
          />
        </label>
      )}

      {extra}
    </div>
  );
}
