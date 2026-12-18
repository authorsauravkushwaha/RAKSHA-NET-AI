import { NavLink, Outlet, useNavigate, useLocation } from 'react-router-dom';
import { useEffect, useState } from 'react';
import { useAuth } from '../contexts/AuthContext';
import { SimulatedTag } from './ui';
import type { RoleName } from '../lib/types';

interface NavItem { to: string; label: string; icon: string; roles?: RoleName[] }
interface NavGroup { title: string; items: NavItem[] }

const NAV: NavGroup[] = [
  { title: 'Command', items: [
    { to: '/authority/overview', label: 'Executive Overview', icon: '◧' },
    { to: '/authority/monitor', label: 'Live Monitoring', icon: '◉' },
    { to: '/authority/map', label: 'Road Risk Map', icon: '🗺' },
  ]},
  { title: 'Intelligence', items: [
    { to: '/authority/near-miss', label: 'Near-Miss Memory', icon: '◌' },
    { to: '/authority/incidents', label: 'Crash Incidents', icon: '⚠' },
    { to: '/authority/analytics', label: 'Analytics & Reports', icon: '▤' },
  ]},
  { title: 'Response', items: [
    { to: '/authority/emergency', label: 'Emergency Response', icon: '✚', roles: ['SYSTEM_ADMIN', 'AUTHORITY', 'DISPATCHER'] },
    { to: '/authority/ambulances', label: 'Ambulance Monitoring', icon: '🚑' },
    { to: '/authority/hospitals', label: 'Hospital Directory', icon: '🏥' },
    { to: '/authority/alerts', label: 'Alert Management', icon: '🔔' },
  ]},
  { title: 'Infrastructure', items: [
    { to: '/authority/sensors', label: 'Sensor Management', icon: '📡' },
    { to: '/authority/health', label: 'System Health', icon: '♥', roles: ['SYSTEM_ADMIN', 'AUTHORITY', 'DISPATCHER', 'ANALYST', 'PARAMEDIC'] },
  ]},
  { title: 'Administration', items: [
    { to: '/authority/users', label: 'Users & Roles', icon: '👥', roles: ['SYSTEM_ADMIN', 'AUTHORITY'] },
    { to: '/authority/audit', label: 'Audit Logs', icon: '🗒', roles: ['SYSTEM_ADMIN', 'AUTHORITY'] },
    { to: '/authority/settings', label: 'Settings & Country Profile', icon: '⚙', roles: ['SYSTEM_ADMIN', 'AUTHORITY'] },
  ]},
  { title: 'Demonstration', items: [
    { to: '/authority/simulation', label: 'Simulation Centre', icon: '▶', roles: ['SYSTEM_ADMIN', 'AUTHORITY', 'DISPATCHER'] },
  ]},
];

const ROLE_LABEL: Record<string, string> = {
  SYSTEM_ADMIN: 'System Admin', AUTHORITY: 'Highway Authority', DISPATCHER: 'Dispatcher',
  PARAMEDIC: 'Paramedic', DRIVER: 'Driver', ANALYST: 'Analyst',
};

export default function Layout() {
  const { user, logout, hasRole } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [open, setOpen] = useState(false);
  useEffect(() => { setOpen(false); }, [location.pathname]);

  return (
    <div className="flex h-screen overflow-hidden bg-shell text-ink">
      {/* Mobile overlay */}
      {open && <button aria-label="Close menu" className="fixed inset-0 z-30 bg-black/60 lg:hidden" onClick={() => setOpen(false)} />}

      <aside className={`fixed z-40 h-full w-72 transform border-r border-edge bg-panel transition-transform duration-200 lg:static lg:translate-x-0 ${open ? 'translate-x-0' : '-translate-x-full'} flex flex-col`}>
        <div className="flex items-center gap-3 border-b border-edge px-4 py-3">
          <img src="/favicon.svg" alt="RAKSHA-NET logo" className="h-9 w-9" />
          <div className="leading-tight">
            <p className="text-sm font-bold tracking-wide">RAKSHA-NET <span className="text-accent">AI</span></p>
            <p className="text-[9px] uppercase tracking-[0.2em] text-inkdim">Road Intelligence Network</p>
          </div>
        </div>
        <nav className="flex-1 overflow-y-auto px-3 py-3">
          {NAV.map((group) => (
            <div key={group.title} className="mb-4">
              <p className="mb-1 px-2 text-[9px] font-bold uppercase tracking-[0.25em] text-inkdim/70">{group.title}</p>
              {group.items.filter((item) => !item.roles || hasRole(...item.roles)).map((item) => (
                <NavLink key={item.to} to={item.to}
                  className={({ isActive }) =>
                    `flex items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors ${
                      isActive ? 'bg-cyan-400/10 text-cyan-300 ring-1 ring-cyan-400/30' : 'text-inkdim hover:bg-panel2 hover:text-ink'
                    }`}>
                  <span aria-hidden className="w-4 text-center opacity-80">{item.icon}</span>
                  {item.label}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="border-t border-edge p-3 text-[9px] leading-snug text-inkdim">
          <SimulatedTag note="demo build" />
          <p className="mt-2">All demonstration facilities, vehicles and incidents are simulated. No emergency service is contacted by this software.</p>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 items-center justify-between gap-3 border-b border-edge bg-panel/80 px-3 backdrop-blur lg:px-5">
          <button className="rounded-md border border-edge p-1.5 text-inkdim hover:text-ink lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu">☰</button>
          <div className="hidden min-w-0 items-center gap-3 md:flex">
            <span className="relative flex h-2.5 w-2.5"><span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" /><span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-emerald-400" /></span>
            <p className="truncate text-[10px] uppercase tracking-[0.2em] text-inkdim">NH-16 · SH-60 · RR-42 corridor — monitored (demo)</p>
          </div>
          <div className="flex items-center gap-3">
            <div className="text-right leading-tight">
              <p className="text-[11px] font-semibold">{user?.full_name}</p>
              <p className="text-[9px] uppercase tracking-widest text-accent">{ROLE_LABEL[user?.role ?? ''] ?? user?.role}</p>
            </div>
            <button onClick={logout} title="Sign out"
              className="rounded-lg border border-edge px-2.5 py-1.5 text-[10px] font-semibold uppercase tracking-wider text-inkdim transition-colors hover:border-red-500/40 hover:text-red-400">
              Sign out
            </button>
          </div>
        </header>
        <main className="min-h-0 flex-1 overflow-y-auto p-4 lg:p-5">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
