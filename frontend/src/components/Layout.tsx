import { NavLink, Outlet } from 'react-router-dom';
import {
  LayoutDashboard,
  Building2,
  PieChart,
  TrendingUp,
  BarChart2,
  Trophy,
  LineChart,
} from 'lucide-react';

const navItems = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/banks', label: 'Banks', icon: Building2 },
  { to: '/market-share', label: 'Market Share', icon: PieChart },
  { to: '/growth', label: 'Growth', icon: TrendingUp },
  { to: '/productivity', label: 'Productivity', icon: BarChart2 },
  { to: '/rankings', label: 'Rankings', icon: Trophy },
  { to: '/trends', label: 'Trends', icon: LineChart },
];

export default function Layout() {
  return (
    <div className="flex h-screen overflow-hidden bg-slate-50">
      {/* Sidebar */}
      <aside className="w-56 flex-shrink-0 bg-slate-900 flex flex-col">
        <div className="px-5 py-6 border-b border-slate-700">
          <h1 className="text-white font-bold text-lg leading-tight">RBI Analytics</h1>
          <p className="text-slate-400 text-xs mt-0.5">Payment Systems</p>
        </div>
        <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
          {navItems.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                  isActive
                    ? 'bg-blue-500 text-white'
                    : 'text-slate-400 hover:bg-slate-700 hover:text-white'
                }`
              }
            >
              <Icon size={17} />
              {label}
            </NavLink>
          ))}
        </nav>
      </aside>

      {/* Main content */}
      <main className="flex-1 overflow-y-auto bg-slate-50 p-6">
        <Outlet />
      </main>
    </div>
  );
}
