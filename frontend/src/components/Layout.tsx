import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { useEffect, useRef, useState } from 'react';
import { useAuth } from '../contexts/AuthContext';
import { SimulatedTag } from './ui';
import { api } from '../lib/api';
import type { RoleName } from '../lib/types';

interface SearchHit { id: string; label: string; score: number }
interface SearchResponse {
  query: string; provider: string; total: number; suggestion: string | null;
  results: Record<string, SearchHit[]>; note?: string;
}
const GROUP_LABEL: Record<string, string> = {
  segments: 'Road segments', hospitals: 'Hospitals', ambulances: 'Ambulances', sensors: 'Sensors', incidents: 'Incidents',
};

interface NavItem { to: string; label: string; icon: string; roles?: RoleName[] }
interface NavGroup { title: string; items: NavItem[] }

const NAV: NavGroup[] = [
  { title: 'Vehicle Integration', items: [
    { to: '/authority/vehicle-pilot', label: 'Vehicle Pilot', icon: '◇', roles: ['SYSTEM_ADMIN', 'AUTHORITY', 'DISPATCHER'] },
  ]},
  { title: 'Road Operations', items: [
    { to: '/odisha-safety', label: 'Odisha Safety Map', icon: '◎' },
    { to: '/authority/field-reports', label: 'Field Report Review', icon: '◇', roles: ['SYSTEM_ADMIN', 'AUTHORITY'] },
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

function GlobalSearch() {
  const [q, setQ] = useState('');
  const [openList, setOpenList] = useState(false);
  const [busy, setBusy] = useState(false);
  const [data, setData] = useState<SearchResponse | null>(null);
  const boxRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (q.trim().length < 2) { setData(null); setBusy(false); return; }
    setBusy(true);
    const t = setTimeout(async () => {
      try {
        const res = await api<SearchResponse>(`/search?q=${encodeURIComponent(q.trim())}&limit=4`);
        setData(res); setOpenList(true);
      } catch { setData(null); } finally { setBusy(false); }
    }, 220);
    return () => clearTimeout(t);
  }, [q]);

  useEffect(() => {
    const onDoc = (e: MouseEvent) => { if (!boxRef.current?.contains(e.target as Node)) setOpenList(false); };
    document.addEventListener('mousedown', onDoc);
    return () => document.removeEventListener('mousedown', onDoc);
  }, []);

  const groups = data ? Object.entries(data.results) : [];

  return (
    <div ref={boxRef} className="relative hidden min-w-0 flex-1 max-w-md md:block">
      <label className="sr-only" htmlFor="global-search">Search the network</label>
      <input id="global-search" value={q} onFocus={() => data && setOpenList(true)}
        onChange={(e) => setQ(e.target.value)}
        placeholder="Search segments, hospitals, ambulances, sensors… (typo-tolerant)"
        className="w-full rounded-lg border border-edge bg-panel2 px-3 py-1.5 text-[11px] outline-none placeholder:text-inkdim/70 focus:border-accent" />
      {openList && (groups.length > 0 || data?.suggestion) && (
        <div className="absolute left-0 right-0 top-full z-30 mt-2 overflow-hidden rounded-xl border border-edge bg-panel shadow-glow">
          {data?.suggestion && (
            <button onClick={() => setQ(data.suggestion!)}
              className="block w-full border-b border-edge px-3 py-2 text-left text-[10px] text-amber-300 hover:bg-panel2">
              Did you mean “<span className="font-bold">{data.suggestion}</span>”?
            </button>
          )}
          {groups.map(([group, hits]) => (
            <div key={group} className="border-b border-edge/50 py-1 last:border-0">
              <p className="px-3 pt-1 text-[9px] font-bold uppercase tracking-widest text-inkdim">{GROUP_LABEL[group] ?? group}</p>
              {hits.map((h) => (
                <button key={h.id} onClick={() => { setOpenList(false); setQ(''); }}
                  className="block w-full px-3 py-1.5 text-left text-[11px] text-ink hover:bg-panel2">
                  {h.label}
                </button>
              ))}
            </div>
          ))}
          <p className="px-3 py-1.5 text-[8px] uppercase tracking-widest text-inkdim/70">
            {busy ? 'Searching…' : `${data?.total ?? 0} related result(s) · provider: ${data?.provider}`}
          </p>
        </div>
      )}
      {openList && data && data.total === 0 && !data.suggestion && (
        <div className="absolute left-0 right-0 top-full z-30 mt-2 rounded-xl border border-edge bg-panel p-3 text-[11px] text-inkdim shadow-glow">
          No direct match — try a segment code (e.g. <span className="text-ink">WB-NH16</span>), a hospital, or an ambulance code (<span className="text-ink">AMB-01</span>).
        </div>
      )}
    </div>
  );
}

export default function Layout() {
  const { user, logout, hasRole } = useAuth();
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
          <button className="rounded-md border border-edge p-1.5 text-inkdim hover:text-ink lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu" aria-expanded={open}>☰</button>
          <GlobalSearch />
          <div className="hidden min-w-0 items-center gap-3 md:flex">
            <span className="h-2 w-2 rounded-full bg-amber-400" aria-hidden />
            <p className="truncate text-[10px] uppercase tracking-[0.2em] text-inkdim">Demonstration workspace</p>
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
