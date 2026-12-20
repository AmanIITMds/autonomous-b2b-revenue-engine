import React from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import {
  Activity, BarChart3, Building2, Database, Gauge, GitBranch, LayoutDashboard,
  LogOut, Mail, Plug, Radar, Settings, Target, Users,
} from 'lucide-react';
import { useAuth } from '../lib/auth';
import { DemoBadge } from './ui';

const NAV = [
  { to: '/', label: 'Overview', icon: LayoutDashboard },
  { to: '/icp', label: 'ICP Builder', icon: Target },
  { to: '/discovery', label: 'Prospect Discovery', icon: Users },
  { to: '/intelligence', label: 'Prospect Intelligence', icon: Radar },
  { to: '/scoring', label: 'Lead Scoring', icon: Gauge },
  { to: '/crm', label: 'CRM Management', icon: Database },
  { to: '/outbound', label: 'Outbound Campaigns', icon: Mail },
  { to: '/automation', label: 'Automation Center', icon: GitBranch },
  { to: '/campaigns', label: 'Campaign Analytics', icon: BarChart3 },
  { to: '/revenue', label: 'Revenue Intelligence', icon: Activity },
  { to: '/integrations', label: 'Integrations', icon: Plug },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export function Layout() {
  const [open, setOpen] = React.useState(false);
  const { user, org, logout } = useAuth();

  return (
    <div className="min-h-screen flex flex-col lg:flex-row bg-slate-50">
      {/* Dark enterprise sidebar */}
      <button className="lg:hidden bg-slate-950 text-white text-left p-4 text-sm" aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? '×  Close menu' : '☰  Revenue Engine'}
      </button>
      <aside className={`${open ? 'flex' : 'hidden'} lg:flex lg:w-64 shrink-0 bg-slate-950 text-slate-300 flex-col border-r border-slate-800`}>
        <div className="px-5 py-4 border-b border-slate-800">
          <div className="flex items-center gap-2 text-white font-semibold text-sm tracking-tight">
            <Building2 className="w-4 h-4 text-indigo-400 shrink-0" />
            <span>Revenue Engine</span>
          </div>
          <p className="text-[11px] text-slate-400 mt-1 truncate">{org?.name || 'GTM Platform'}</p>
        </div>

        <nav className="flex-1 px-3 py-4 space-y-0.5 overflow-y-auto">
          {NAV.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                onClick={() => setOpen(false)}
                key={item.to}
                to={item.to}
                end={item.to === '/'}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 px-3 py-2 rounded-md text-xs font-medium transition-colors ${
                    isActive
                      ? 'bg-slate-800 text-white'
                      : 'text-slate-400 hover:text-white hover:bg-slate-900'
                  }`
                }
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="p-4 border-t border-slate-800 text-xs">
          <div className="flex items-center justify-between gap-2 mb-2">
            <div className="truncate">
              <div className="text-slate-200 font-medium truncate">{user?.full_name}</div>
              <div className="text-slate-500 truncate">{user?.email}</div>
            </div>
          </div>
          <button
            onClick={logout}
            className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded text-slate-400 hover:text-white hover:bg-slate-900 transition-colors cursor-pointer"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span>Sign out</span>
          </button>
        </div>
      </aside>

      {/* Main workspace */}
      <div className="flex-1 flex flex-col min-w-0">
        {org?.is_demo && (
          <div className="bg-amber-50 border-b border-amber-200 px-6 py-2 flex items-center justify-between text-xs text-amber-900">
            <div className="flex items-center gap-2">
              <DemoBadge />
              <span>
                Fictional HRTech accounts. Revenue, CRM activity and email delivery are simulated.
              </span>
            </div>
          </div>
        )}
        <main className="flex-1 p-3 sm:p-6 overflow-x-auto max-w-[1440px] w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
