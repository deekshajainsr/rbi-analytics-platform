import { useQuery } from '@tanstack/react-query';
import client from './client';
import type {
  HealthResponse,
  Page,
  BankSummary,
  BankRow,
  KpiRow,
  MarketShareRow,
  GrowthPeriodicRow,
  GrowthCagrRow,
  ProductivityRow,
  RankingRow,
  TrendRow,
} from '../types/api';

function cleanParams(params: Record<string, unknown>): Record<string, string> {
  const result: Record<string, string> = {};
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== '') {
      result[k] = String(v);
    }
  }
  return result;
}

export function useHealth() {
  return useQuery<HealthResponse>({
    queryKey: ['health'],
    queryFn: async () => {
      const res = await client.get<HealthResponse>('/health');
      return res.data;
    },
    staleTime: 30_000,
  });
}

export function useBanks(params: {
  category?: string;
  bank?: string;
  limit?: number;
  offset?: number;
} = {}) {
  return useQuery<Page<BankSummary>>({
    queryKey: ['banks', params],
    queryFn: async () => {
      const res = await client.get<Page<BankSummary>>('/banks', {
        params: cleanParams(params as Record<string, unknown>),
      });
      return res.data;
    },
    staleTime: 60_000,
  });
}

export function useBank(
  name: string,
  params: { year?: number; month?: number; limit?: number } = {}
) {
  return useQuery<Page<BankRow>>({
    queryKey: ['bank', name, params],
    queryFn: async () => {
      const res = await client.get<Page<BankRow>>(`/banks/${encodeURIComponent(name)}`, {
        params: cleanParams(params as Record<string, unknown>),
      });
      return res.data;
    },
    enabled: !!name,
    staleTime: 60_000,
  });
}

export function useKpi(params: {
  year?: number;
  month?: number;
  granularity?: string;
  category?: string;
  limit?: number;
} = {}) {
  return useQuery<Page<KpiRow>>({
    queryKey: ['kpi', params],
    queryFn: async () => {
      const res = await client.get<Page<KpiRow>>('/kpi', {
        params: cleanParams(params as Record<string, unknown>),
      });
      return res.data;
    },
    staleTime: 60_000,
  });
}

export function useMarketShare(params: {
  year?: number;
  month?: number;
  category?: string;
  bank?: string;
  limit?: number;
  sort?: string;
} = {}) {
  return useQuery<Page<MarketShareRow>>({
    queryKey: ['market-share', params],
    queryFn: async () => {
      const res = await client.get<Page<MarketShareRow>>('/market-share', {
        params: cleanParams(params as Record<string, unknown>),
      });
      return res.data;
    },
    staleTime: 60_000,
  });
}

export function useGrowth(params: {
  type?: string;
  year?: number;
  month?: number;
  bank?: string;
  category?: string;
  metric?: string;
  limit?: number;
} = {}) {
  return useQuery<Page<GrowthPeriodicRow | GrowthCagrRow>>({
    queryKey: ['growth', params],
    queryFn: async () => {
      const res = await client.get<Page<GrowthPeriodicRow | GrowthCagrRow>>('/growth', {
        params: cleanParams(params as Record<string, unknown>),
      });
      return res.data;
    },
    staleTime: 60_000,
  });
}

export function useGrowthPeriodic(params: {
  type?: string;
  year?: number;
  month?: number;
  bank?: string;
  category?: string;
  metric?: string;
  limit?: number;
} = {}) {
  return useQuery<Page<GrowthPeriodicRow>>({
    queryKey: ['growth-periodic', params],
    queryFn: async () => {
      const res = await client.get<Page<GrowthPeriodicRow>>('/growth', {
        params: cleanParams(params as Record<string, unknown>),
      });
      return res.data;
    },
    staleTime: 60_000,
  });
}

export function useGrowthCagr(params: {
  bank?: string;
  category?: string;
  metric?: string;
  limit?: number;
} = {}) {
  return useQuery<Page<GrowthCagrRow>>({
    queryKey: ['growth-cagr', params],
    queryFn: async () => {
      const res = await client.get<Page<GrowthCagrRow>>('/growth', {
        params: cleanParams({ ...params, type: 'cagr' } as Record<string, unknown>),
      });
      return res.data;
    },
    staleTime: 60_000,
  });
}

export function useProductivity(params: {
  year?: number;
  month?: number;
  bank?: string;
  category?: string;
  sort?: string;
  limit?: number;
} = {}) {
  return useQuery<Page<ProductivityRow>>({
    queryKey: ['productivity', params],
    queryFn: async () => {
      const res = await client.get<Page<ProductivityRow>>('/productivity', {
        params: cleanParams(params as Record<string, unknown>),
      });
      return res.data;
    },
    staleTime: 60_000,
  });
}

export function useRankings(params: {
  ranking_type?: string;
  rank_type?: string;
  year?: number;
  month?: number;
  metric?: string;
  limit?: number;
} = {}) {
  return useQuery<Page<RankingRow>>({
    queryKey: ['rankings', params],
    queryFn: async () => {
      const res = await client.get<Page<RankingRow>>('/rankings', {
        params: cleanParams(params as Record<string, unknown>),
      });
      return res.data;
    },
    staleTime: 60_000,
  });
}

export function useTrends(params: {
  scope?: string;
  metric?: string;
  year?: number;
  month?: number;
  bank?: string;
  category?: string;
  limit?: number;
} = {}) {
  return useQuery<Page<TrendRow>>({
    queryKey: ['trends', params],
    queryFn: async () => {
      const res = await client.get<Page<TrendRow>>('/trends', {
        params: cleanParams(params as Record<string, unknown>),
      });
      return res.data;
    },
    staleTime: 60_000,
  });
}
