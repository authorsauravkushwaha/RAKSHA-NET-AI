import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../../contexts/AuthContext';
import { useApi } from '../../lib/hooks';
import { api, ApiError } from '../../lib/api';
import type { Alert, RiskAssessment, RoadSegment } from '../../lib/types';

/**
 * Driver PWA — designed for at-a-glance use. Large type, minimal interaction,
 * no fine-grained controls that would encourage phone use while driving.
 * All data is the demo corridor in West Bengal, India (simulated).
 */
export default function DriverHome() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const { data: riskData } = useApi<{ segments: { segment: RoadSegment; latest_assessment: RiskAssessment | null }[] }>('/risk/segments', 8000);
  const { data: alertsData } = useApi<{ alerts: Alert[] }>('/alerts?limit=20', 8000);
  const [report, setReport] = useState<{ kind: 'hazard' | 'crash' | 'obstacle'; note: string } | null>(null);
  const [sent, setSent] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [privacy, setPrivacy] = useState({ shareLocation: true, sharePlateHash: false, analytics: true });
  const [clock, setClock] = useState(new Date());

  useEffect(() => { const id = window.setInterval(() => setClock(new Date()), 1000); return () => window.clearInterval(id); }, []);

  // The demo car is "approaching" the NH-16 curve segment.
  const current = useMemo(() => {
    const list = riskData?.segments ?? [];
    return list.find((s) => s.segment.code === 'WB-NH16-KM112-113') ?? list[0];
  }, [riskData]);
  const risk = current?.latest_assessment ?? null;
  const limit = current?.segment.speed_limit_kmh ?? 80;
  const advisory = risk?.advisory_speed_kmh ?? limit;
  const driverAlerts = (alertsData?.alerts ?? []).filter((a) => a.audience === 'driver' || a.audience === 'all');

  const submitReport = async () => {
    if (!report) return;
    setBusy(true); setError(null);
    try {
      if (report.kind === 'hazard' && report.note.trim()) {
        await api(`/near-misses`, { method: 'POST', body: JSON.stringify({
          road_segment_id: current?.segment.id ?? null, event_type: 'unspecified_conflict',
          lat: current?.segment.start_lat ?? 22.3355, lng: current?.segment.start_lng ?? 87.3235,
          severity: 'moderate', confidence: 0.4, sensor_source: 'simulated',
          relative_speed_kmh: null, ttc_seconds: null, pet_seconds: null,
          vehicle_a: `DRIVER-APP-${(user?.id ?? 'anon').slice(0, 6)}`, vehicle_b: null,
        }) });
      }
      await api('/incidents', { method: 'POST', body: JSON.stringify({
        road_segment_id: current?.segment.id ?? null,
        lat: current?.segment.start_lat ?? 22.3355, lng: current?.segment.start_lng ?? 87.3235,
        description: `Driver SOS (${report.kind}): ${report.note || 'emergency assistance requested via driver app (SIMULATION — no real call placed)'}`,
        source: 'manual', signal_type: 'manual_report', signal_confidence: 0.5,
      }) });
      setSent('Report received. Demonstration only — no emergency services were contacted.');
      setReport(null);
    } catch (e) {
      setError(e instanceof ApiError ? String(e.detail ?? e.message) : 'Failed to send report');
    } finally { setBusy(false); }
  };

  return (
    <div className="min-h-screen bg-shell text-ink">
      {/* Status bar */}
      <header className="flex items-center justify-between border-b border-edge bg-panel px-4 py-2.5">
        <div className="flex items-center gap-2">
          <img src="/favicon.svg" alt="" className="h-7 w-7" />
          <div className="leading-tight">
            <p className="text-[11px] font-bold">RAKSHA-NET <span className="text-accent">Driver</span></p>
            <p className="text-[8px] uppercase tracking-widest text-fuchsia-300">Simulation mode</p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <p className="font-mono text-xs text-inkdim tabular-nums">{clock.toLocaleTimeString('en-GB')}</p>
          <button onClick={logout} className="rounded-md border border-edge px-2 py-1 text-[9px] font-bold uppercase text-inkdim">Exit</button>
        </div>
      </header>

      <main className="mx-auto max-w-md px-4 pb-24 pt-4">
        {/* Current stretch card */}
        <section className="rounded-2xl border border-edge bg-panel p-5 text-center shadow-glow">
          <p className="text-[10px] uppercase tracking-[0.25em] text-inkdim">Approaching (demo corridor)</p>
          <p className="mt-1 text-sm font-semibold leading-snug">{current?.segment.name ?? 'NH-16 curve — demo segment'}</p>

          <div className="mt-4 flex items-center justify-center gap-6">
            <div>
              <p className="text-[9px] uppercase tracking-widest text-inkdim">Limit</p>
              <p className="text-4xl font-extrabold tabular-nums text-ink">{limit}</p>
            </div>
            <div className="h-14 w-px bg-edge" />
            <div>
              <p className="text-[9px] uppercase tracking-widest text-accent">Advisory</p>
              <p className={`text-6xl font-black tabular-nums ${risk && risk.risk_score >= 51 ? 'text-red-400' : risk && risk.risk_score >= 26 ? 'text-amber-300' : 'text-emerald-400'}`}>{advisory}</p>
            </div>
          </div>
          <p className="mt-2 text-[9px] leading-snug text-inkdim">Advisory only — never above the legal limit and never an official restriction. RiskCast factors: {risk?.factors.slice(0, 3).map(f => f.label).join(' · ') || 'no elevated factors'}</p>
          {risk && <p className="mt-1 text-[8px] uppercase tracking-widest text-inkdim/70">score {risk.risk_score}/100 ({risk.category}) · confidence {Math.round(risk.confidence * 100)}% · {risk.data_source}</p>}
        </section>

        {/* Hazard alerts */}
        <section className="mt-4">
          <p className="mb-1.5 text-[10px] font-bold uppercase tracking-[0.25em] text-inkdim">Active warnings on your stretch</p>
          <div className="space-y-2">
            {driverAlerts.slice(0, 3).map((a) => (
              <div key={a.id} role="alert" className={`rounded-xl border-l-4 p-3 ${a.level === 'critical' ? 'border-red-500 bg-red-500/10' : a.level === 'danger' ? 'border-orange-500 bg-orange-500/10' : 'border-amber-400 bg-amber-400/10'}`}>
                <p className="text-[11px] font-bold">{a.title}</p>
                <p className="mt-0.5 text-[10px] leading-snug text-ink/90">{a.message}</p>
              </div>
            ))}
            {driverAlerts.length === 0 && <p className="rounded-xl border border-edge bg-panel p-3 text-[11px] text-inkdim">No active warnings. Drive safe — and never operate this phone while moving.</p>}
          </div>
        </section>

        {/* One-tap SOS */}
        <button onClick={() => { setReport({ kind: 'crash', note: '' }); setSent(null); }}
          className="mt-4 flex w-full items-center justify-center gap-3 rounded-2xl border-2 border-red-500 bg-red-600/20 py-5 text-lg font-black uppercase tracking-[0.2em] text-red-300 transition-transform active:scale-[0.98]"
          aria-label="SOS — report emergency">
          <span className="text-2xl">SOS</span>
        </button>
        <p className="mt-1 text-center text-[8px] uppercase tracking-widest text-inkdim">Demo only — never dials a real emergency number</p>
        {sent && <p role="status" className="mt-2 rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-center text-[11px] text-emerald-300">{sent}</p>}
        {error && <p role="alert" className="mt-2 rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-center text-[11px] text-red-300">{error}</p>}

        {/* Report hazard / crash */}
        <div className="mt-3 grid grid-cols-2 gap-2">
          <button onClick={() => { setReport({ kind: 'hazard', note: '' }); setSent(null); }} className="rounded-xl border border-amber-400/40 bg-amber-400/10 py-3 text-[10px] font-bold uppercase tracking-widest text-amber-300">⚠ Report hazard</button>
          <button onClick={() => { setReport({ kind: 'obstacle', note: '' }); setSent(null); }} className="rounded-xl border border-orange-500/40 bg-orange-500/10 py-3 text-[10px] font-bold uppercase tracking-widest text-orange-300">🚧 Report obstacle</button>
        </div>

        {report && (
          <div className="mt-3 rounded-xl border border-edge bg-panel p-4">
            <p className="text-[10px] font-bold uppercase tracking-widest text-inkdim">Details — {report.kind}</p>
            <textarea autoFocus value={report.note} onChange={(e) => setReport({ ...report, note: e.target.value })} rows={2}
              placeholder={report.kind === 'crash' ? 'Describe the situation (location, vehicles, injuries if visible)…' : 'Describe the hazard…'}
              className="mt-2 w-full rounded-lg border border-edge bg-panel2 p-2 text-xs outline-none focus:border-accent" />
            <div className="mt-2 flex gap-2">
              <button disabled={busy} onClick={submitReport} className="flex-1 rounded-lg border border-cyan-400/40 bg-cyan-400/10 py-2 text-[10px] font-bold uppercase tracking-widest text-cyan-300 disabled:opacity-50">{busy ? 'Sending…' : 'Send report'}</button>
              <button onClick={() => setReport(null)} className="rounded-lg border border-edge px-4 py-2 text-[10px] font-bold uppercase text-inkdim">Cancel</button>
            </div>
          </div>
        )}

        {/* Privacy controls */}
        <section className="mt-5 rounded-xl border border-edge bg-panel p-4">
          <p className="text-[10px] font-bold uppercase tracking-[0.25em] text-inkdim">Privacy</p>
          {[
            { key: 'shareLocation', label: 'Share precise location for hazard reports', desc: 'Needed to place the report on the map. Never sold or used for ads.' },
            { key: 'sharePlateHash', label: 'Allow one-way plate hash matching (optional)', desc: 'Off by default. Raw plates are never stored; hash rotates daily.' },
            { key: 'analytics', label: 'Anonymous driving statistics', desc: 'Aggregated corridor analytics. No personal profile is built.' },
          ].map((row) => (
            <div key={row.key} className="mt-2 flex items-start justify-between gap-3 border-t border-edge/60 pt-2">
              <div className="min-w-0"><p className="text-[10px] font-semibold leading-snug">{row.label}</p><p className="text-[8px] leading-snug text-inkdim">{row.desc}</p></div>
              <button role="switch" aria-checked={(privacy as Record<string, boolean>)[row.key]} aria-label={row.label}
                onClick={() => setPrivacy((p) => ({ ...p, [row.key]: !(p as Record<string, boolean>)[row.key] }))}
                className={`relative h-6 w-11 shrink-0 rounded-full transition-colors ${(privacy as Record<string, boolean>)[row.key] ? 'bg-cyan-500/70' : 'bg-edge'}`}>
                <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all ${(privacy as Record<string, boolean>)[row.key] ? 'left-[22px]' : 'left-0.5'}`} />
              </button>
            </div>
          ))}
        </section>
      </main>

      {/* Bottom nav */}
      <nav className="fixed inset-x-0 bottom-0 z-10 border-t border-edge bg-panel/95 backdrop-blur">
        <div className="mx-auto flex max-w-md items-stretch justify-around">
          {[['⚠', 'Alerts'], ['🗺', 'Danger zones'], ['SOS', 'Emergency'], ['☰', 'History']].map(([icon, label], i) => (
            <button key={i} className="flex flex-col items-center gap-0.5 px-4 py-2.5 text-[8px] font-bold uppercase tracking-widest text-inkdim transition-colors hover:text-accent" onClick={() => i === 2 ? setReport({ kind: 'crash', note: '' }) : undefined}>
              <span className="text-base" aria-hidden>{icon}</span>{label}
            </button>
          ))}
        </div>
      </nav>
    </div>
  );
}
