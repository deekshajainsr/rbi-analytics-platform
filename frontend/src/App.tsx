import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import Layout from './components/Layout';
import DashboardPage from './pages/DashboardPage';
import BanksPage from './pages/BanksPage';
import BankDetailPage from './pages/BankDetailPage';
import MarketSharePage from './pages/MarketSharePage';
import GrowthPage from './pages/GrowthPage';
import ProductivityPage from './pages/ProductivityPage';
import RankingsPage from './pages/RankingsPage';
import TrendsPage from './pages/TrendsPage';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/banks" element={<BanksPage />} />
            <Route path="/banks/:bankName" element={<BankDetailPage />} />
            <Route path="/market-share" element={<MarketSharePage />} />
            <Route path="/growth" element={<GrowthPage />} />
            <Route path="/productivity" element={<ProductivityPage />} />
            <Route path="/rankings" element={<RankingsPage />} />
            <Route path="/trends" element={<TrendsPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
