import { type ReactNode } from 'react';
import { fmtPct } from '../utils/format';

type Color = 'blue' | 'emerald' | 'violet' | 'amber' | 'rose';

interface MetricCardProps {
  title: string;
  value: string | number;
  subtitle?: string;
  trend?: number;
  icon?: ReactNode;
  color?: Color;
}

const colorMap: Record<Color, { bg: string; text: string }> = {
  blue: { bg: 'bg-blue-100', text: 'text-blue-600' },
  emerald: { bg: 'bg-emerald-100', text: 'text-emerald-600' },
  violet: { bg: 'bg-violet-100', text: 'text-violet-600' },
  amber: { bg: 'bg-amber-100', text: 'text-amber-600' },
  rose: { bg: 'bg-rose-100', text: 'text-rose-600' },
};

export default function MetricCard({
  title,
  value,
  subtitle,
  trend,
  icon,
  color = 'blue',
}: MetricCardProps) {
  const { bg, text } = colorMap[color];
  const trendPositive = trend !== undefined && trend > 0;
  const trendNegative = trend !== undefined && trend < 0;

  return (
    <div className="bg-white border border-slate-200 rounded-xl shadow-sm p-5 flex flex-col gap-3">
      <div className="flex items-start justify-between">
        <p className="text-sm font-medium text-slate-500">{title}</p>
        {icon && (
          <span className={`w-9 h-9 flex items-center justify-center rounded-lg ${bg} ${text}`}>
            {icon}
          </span>
        )}
      </div>
      <div>
        <p className="text-2xl font-bold text-slate-900 leading-none">{value}</p>
        {subtitle && <p className="text-xs text-slate-500 mt-1">{subtitle}</p>}
      </div>
      {trend !== undefined && (
        <div className="flex items-center gap-1">
          <span
            className={`text-xs font-semibold px-2 py-0.5 rounded-full ${
              trendPositive
                ? 'bg-emerald-50 text-emerald-600'
                : trendNegative
                ? 'bg-red-50 text-red-600'
                : 'bg-slate-100 text-slate-500'
            }`}
          >
            {trendPositive ? '▲' : trendNegative ? '▼' : '–'} {fmtPct(Math.abs(trend))}
          </span>
          <span className="text-xs text-slate-400">vs last month</span>
        </div>
      )}
    </div>
  );
}
