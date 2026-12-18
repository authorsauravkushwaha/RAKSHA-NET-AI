import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../../contexts/AuthContext';
import { useApi } from '../../lib/hooks';
import { api, ApiError } from '../../lib/api';
import { Badge, EmptyState, Loading, SimulatedTag } from '../../components/ui';
import { incidentStateBadge, timeAgo, fmtDateTime } from '../../lib/format';
import type { Ambulance, CrashIncident, Hospital } from '../../lib/types';

/**
 * Dedicated emergency response console for dispatchers and paramedics —
 * separate full-screen experience with minimal chrome, large targets,
 * and zero decorative noise. Simulated build: nothing contacts real services.
 */
export default function EmergencyConsole() {
  const { user, logout } = useAuth();
  const { data, loading, refresh } = useApi<{ incidents: CrashIncident[] }>('/incidents?limit=30', 4000);
  const { data: hospData } = useApi<{ hospitals: Hospital[] }>('/hospitals', 30000);
  const { data: ambData } = useApi<{ ambulances: Ambulance[] }>('/ambulances', 8000);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [clock, setClock] = useState(new Date());

  useEffect(() => { const id = window.setInterval(() => setClock(new Date()), 1000); return () => window.clearInterval(id); }, []);
  const incidents = data?.incidents ?? [];
  const active = useMemo(() => incidents.filter((i) => !['RESOLVED', 'FALSE_ALARM'].includes(i.state)), [incidents]);
  const selected = useMemo(() => incidents.find((i) => i.id === selectedId) ?? active[0] ?? null, [incidents, selectedId, active]);

  const act = async (id: string, path: string, body?: unknown) => {
    setBusy(id + path); setError(null);
    try { await api(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) }); await refresh(); }
    catch (e) { setError(e instanceof ApiError ? String(e.detail ?? e.message) : (e as Error).message); }
    finally { setBusy(null); }
  };

  return (
    <div className="flex h-screen flex-col bg-shell text-ink">
      <header className="flex h-14 shrink-0 items-center justify-between border-b border-red-900/50 bg-[#160d0d] px-4">
        <div className="flex items-center gap-3">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg border border-red-500/50 bg-red-500/15 text-lg">✚</span>
          <div className="leading-tight">
            <p className="text-xs font-black uppercase tracking-[0.2em] text-red-300">LifeBridge · Emergency Console</p>
            <p className="text-[8px] uppercase tracking-widest text-inkdim">{user?.full_name} · {user?.role} · SIMULATION — no real dispatch</p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <SimulatedTag note="console" />
          <p className="font-mono text-lg font-bold tabular-nums text-red-200">{clock.toLocaleTimeString('en-GB')}</p>
          <Link to="/authority/overview" className="hidden rounded-md border border-edge px-3 py-1.5 text-[9px] font-bold uppercase tracking-widest text-inkdim hover:text-ink sm:block">Authority view</Link>
          <button onClick={logout} className="rounded-md border border-red-500/40 px-3 py-1.5 text-[9px] font-bold uppercase tracking-widest text-red-300 hover:bg-red-500/10">Exit</button>
        </div>
      </header>

      <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-5">
        {/* Case rail */}
        <aside className="min-h-0 overflow-y-auto border-r border-edge bg-panel p-3 lg:col-span-2">
          <p className="mb-2 flex items-center justify-between text-[10px] font-bold uppercase tracking-[0.25em] text-inkdim">
            Active cases <span className="rounded-full bg-red-500/20 px-2 py-0.5 font-mono text-red-300">{active.length}</span>
          </p>
          {loading && !data && <Loading label="Loading cases…" />}
          <div className="space-y-2">
            {active.map((i) => (
              <button key={i.id} onClick={() => setSelectedId(i.id)}
                className={`w-full rounded-xl border p-3 text-left transition-all ${selected?.id === i.id ? 'border-red-500/60 bg-red-500/10 ring-1 ring-red-500/30' : 'border-edge bg-panel2 hover:border-edge2'}`}>
                <div className="flex items-center justify-between gap-2">
                  <Badge className={incidentStateBadge(i.state)}>{i.state}</Badge>
                  <span className="font-mono text-[9px] text-inkdim">{timeAgo(i.created_at)}</span>
                </div>
                <p className="mt-1.5 line-clamp-2 text-[11px] leading-snug">{i.description}</p>
                <p className="mt-1 text-[9px] text-inkdim">vehicles: {i.vehicles_involved ?? 'unknown'} · blockage: {i.possible_blockage == null ? 'unknown' : i.possible_blockage ? 'likely' : 'no'} · conf {Math.round(i.detection_confidence * 100)}%</p>
              </button>
            ))}
            {active.length === 0 && !loading && <EmptyState title="No active cases" hint="When ImpactGuard verifies a crash, it appears here for acknowledgement and dispatch." />}
          </div>
        </aside>

        {/* Case detail */}
        <section className="min-h-0 overflow-y-auto p-4 lg:col-span-3">
          {!selected ? <EmptyState title="Select a case" /> : (
            <div className="mx-auto max-w-3xl space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-edge pb-3">
                <div>
                  <div className="flex items-center gap-2">
                    <Badge className={incidentStateBadge(selected.state)}>{selected.state}</Badge>
                    <h1 className="font-mono text-sm text-inkdim">#{selected.id.slice(0, 8)}</h1>
                  </div>
                  <p className="mt-1.5 text-[10px] text-inkdim">Declared {fmtDateTime(selected.created_at)} · coords {selected.lat.toFixed(5)}, {selected.lng.toFixed(5)} · source {selected.source}</p>
                </div>
                <p className="text-3xl font-black tabular-nums text-red-400">{Math.round(selected.detection_confidence * 100)}<span className="text-xs text-inkdim">%</span></p>
              </div>

              <p className="rounded-xl border border-edge bg-panel p-4 text-sm leading-relaxed">{selected.description}</p>

              {/* Evidence strip */}
              <div>
                <p className="text-[9px] font-bold uppercase tracking-[0.25em] text-inkdim">Evidence ({selected.evidence.length})</p>
                <div className="mt-1.5 flex flex-wrap gap-2">
                  {selected.evidence.map((e) => (
                    <div key={e.id} className="rounded-lg border border-edge bg-panel2 px-3 py-2 text-[10px]">
                      <span className="font-mono font-bold uppercase text-cyan-300">{e.signal_type}</span>
                      <span className="text-inkdim"> · {Math.round(e.confidence * 100)}%</span>
                    </div>
                  ))}
                  {selected.evidence.length === 0 && <p className="text-[10px] text-inkdim">Awaiting first corroborating signal.</p>}
                </div>
              </div>

              {/* Big action row */}
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <button disabled={busy !== null} onClick={() => act(selected.id, `/incidents/${selected.id}/verify`, { operator_confirmed: true, note: 'Console operator verification' })}
                  className="rounded-xl border-2 border-red-500/60 bg-red-500/15 px-3 py-4 text-[10px] font-black uppercase tracking-widest text-red-200 hover:bg-red-500/25 disabled:opacity-40">✓ Verify</button>
                <button disabled={busy !== null} onClick={() => { const r = window.prompt('False-alarm reason (min 3 chars):'); if (r && r.trim().length >= 3) act(selected.id, `/incidents/${selected.id}/reject`, { reason: r.trim() }); }}
                  className="rounded-xl border-2 border-slate-600 bg-slate-800/40 px-3 py-4 text-[10px] font-black uppercase tracking-widest text-slate-300 hover:border-slate-400 disabled:opacity-40">✗ False alarm</button>
                <button disabled={busy !== null} onClick={() => act(selected.id, `/incidents/${selected.id}/secondary-hazard`)}
                  className="rounded-xl border-2 border-orange-500/60 bg-orange-500/15 px-3 py-4 text-[10px] font-black uppercase tracking-widest text-orange-200 hover:bg-orange-500/25 disabled:opacity-40">⚠ Warn drivers</button>
                <button disabled={busy !== null || selected.state !== 'VERIFIED' && selected.state !== 'DISPATCH_PENDING' && selected.state !== 'ACKNOWLEDGED'} onClick={() => act(selected.id, '/emergency/recommend', { incident_id: selected.id, required_capabilities: [] }).then(() => { window.location.hash = ''; })}
                  className="rounded-xl border-2 border-cyan-400/60 bg-cyan-400/15 px-3 py-4 text-[10px] font-black uppercase tracking-widest text-cyan-200 hover:bg-cyan-400/25 disabled:opacity-40">▣ Recommend</button>
              </div>
              {error && <p role="alert" className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-[11px] text-red-300">{error}</p>}

              {/* Resources snapshot */}
              <div className="grid gap-3 md:grid-cols-2">
                <div className="rounded-xl border border-edge bg-panel p-3">
                  <p className="text-[9px] font-bold uppercase tracking-[0.25em] text-inkdim">Ambulances</p>
                  {(ambData?.ambulances ?? []).map((a) => (
                    <div key={a.id} className="mt-1 flex items-center justify-between border-b border-edge/50 py-1 text-[10px]">
                      <span className="font-mono font-bold">{a.code} <span className="font-sans font-normal text-inkdim">({a.vehicle_type})</span></span>
                      <span className={a.availability === 'available' ? 'text-emerald-400' : 'text-amber-300'}>{a.availability}</span>
                    </div>
                  ))}
                </div>
                <div className="rounded-xl border border-edge bg-panel p-3">
                  <p className="text-[9px] font-bold uppercase tracking-[0.25em] text-inkdim">Trauma facilities</p>
                  {(hospData?.hospitals ?? []).map((h) => (
                    <div key={h.id} className="mt-1 flex items-center justify-between gap-2 border-b border-edge/50 py-1 text-[10px]">
                      <span className="truncate">{h.name.replace(' (DEMO)', '')}</span>
                      <span className={`shrink-0 ${h.ed_available ? 'text-emerald-400' : 'text-red-400'}`}>ED {h.ed_available ? 'open' : 'closed'} · T{h.trauma_capability}</span>
                    </div>
                  ))}
                </div>
              </div>
              <p className="text-center text-[8px] uppercase tracking-widest text-inkdim/60">All facilities and units shown are simulated demonstration resources · No real dispatch occurs from this console</p>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
