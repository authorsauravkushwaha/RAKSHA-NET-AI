import { useCallback, useEffect, useRef, useState } from 'react';
import { useAuth } from '../../contexts/AuthContext';
import { api, ApiError } from '../../lib/api';
import { Badge, ErrorBanner, PageHeader, Panel, SimulatedTag } from '../../components/ui';
import type { SimulationStatus } from '../../lib/types';

const KIND_TONE: Record<string, string> = {
  risk: 'text-amber-300', incident: 'text-red-400', near_miss: 'text-orange-300',
  recommendation: 'text-cyan-300', network: 'text-fuchsia-300', telemetry: 'text-slate-400',
  error: 'text-red-400', action: 'text-emerald-400', info: 'text-emerald-300',
};

export default function Simulation() {
  const { hasRole } = useAuth();
  const [status, setStatus] = useState<SimulationStatus | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [speed, setSpeed] = useState(2);
  const [busy, setBusy] = useState<string | null>(null);
  const [selected, setSelected] = useState<string>('crash');
  const logRef = useRef<HTMLDivElement>(null);
  const canRun = hasRole('SYSTEM_ADMIN', 'AUTHORITY', 'DISPATCHER');

  const refresh = useCallback(async () => {
    try {
      const res = await api<{ status: SimulationStatus }>('/simulation/status');
      setStatus(res.status); setError(null);
    } catch (e) { setError(e as Error); }
  }, []);

  useEffect(() => { refresh(); const id = window.setInterval(refresh, 1500); return () => window.clearInterval(id); }, [refresh]);
  useEffect(() => { logRef.current?.scrollTo({ top: logRef.current.scrollHeight }); }, [status?.log.length]);

  const start = async (scenario: string) => {
    setBusy(scenario); setError(null);
    try { const res = await api<{ status: SimulationStatus }>('/simulation/start', { method: 'POST', body: JSON.stringify({ scenario, speed }) }); setStatus(res.status); }
    catch (e) { setError(e as Error); } finally { setBusy(null); }
  };
  const stop = async () => { setBusy('stop'); try { const res = await api<{ status: SimulationStatus }>('/simulation/stop', { method: 'POST' }); setStatus(res.status); } catch (e) { setError(e as Error); } finally { setBusy(null); } };
  const reset = async () => {
    if (!window.confirm('Reset ALL demo data? Every simulated record will be deleted and the seed baseline restored.')) return;
    setBusy('reset');
    try { const res = await api<{ status: SimulationStatus }>('/simulation/reset', { method: 'POST' }); setStatus(res.status); } catch (e) { setError(e as Error); } finally { setBusy(null); }
  };

  return (
    <div>
      <PageHeader title="Simulation Centre"
        description="Deterministic, repeatable scenarios driving the real backend services — risk engine, Near-Miss Memory, crash state machine and LifeBridge. Everything produced here is labelled simulated."
        right={<SimulatedTag note="all scenarios" />} />
      <ErrorBanner error={error} onRetry={refresh} />

      <div className="grid gap-4 xl:grid-cols-5">
        <div className="space-y-3 xl:col-span-3">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-edge bg-panel px-4 py-2.5">
            <div className="flex items-center gap-3 text-[10px] uppercase tracking-widest text-inkdim">
              Status: {status?.running ? <Badge className="border-emerald-500/40 bg-emerald-500/10 text-emerald-300">RUNNING · {status.scenario}</Badge> : <Badge className="border-slate-600 bg-slate-800/40 text-slate-400">IDLE</Badge>}
              {status && !status.gateway_online && <Badge className="border-red-500/40 bg-red-500/10 text-red-300">GATEWAY OFFLINE</Badge>}
              {status && status.queued_messages > 0 && <Badge className="border-amber-400/40 bg-amber-400/10 text-amber-300">{status.queued_messages} msgs queued</Badge>}
            </div>
            <div className="flex items-center gap-2">
              <label className="text-[9px] uppercase tracking-widest text-inkdim">Speed
                <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))} className="ml-2 rounded-md border border-edge bg-panel2 px-2 py-1 text-[10px] outline-none">
                  {[0.5, 1, 2, 4, 8].map((s) => <option key={s} value={s}>{s}×</option>)}
                </select>
              </label>
              <button onClick={stop} disabled={!status?.running || busy !== null} className="rounded-md border border-red-500/40 bg-red-500/10 px-3 py-1.5 text-[10px] font-bold uppercase tracking-widest text-red-300 hover:bg-red-500/20 disabled:opacity-40">■ Stop</button>
              <button onClick={reset} disabled={busy !== null} className="rounded-md border border-amber-400/40 bg-amber-400/10 px-3 py-1.5 text-[10px] font-bold uppercase tracking-widest text-amber-300 hover:bg-amber-400/20 disabled:opacity-40">↺ Reset demo</button>
            </div>
          </div>

          <div className="grid gap-2 sm:grid-cols-2">
            {(status?.scenarios ?? []).map((s) => (
              <div key={s.id} role="button" tabIndex={0} onClick={() => setSelected(s.id)} onKeyDown={(e) => e.key === 'Enter' && setSelected(s.id)}
                className={`cursor-pointer rounded-xl border p-3 text-left transition-all outline-none focus-visible:border-accent ${selected === s.id ? 'border-cyan-400/60 bg-cyan-400/5 ring-1 ring-cyan-400/30' : 'border-edge bg-panel hover:border-edge2'}`}>
                <div className="flex items-start justify-between gap-2">
                  <p className="text-[11px] font-bold leading-snug">{s.title}</p>
                  <button disabled={!canRun || busy !== null || status?.running} onClick={(e) => { e.stopPropagation(); start(s.id); }}
                    className="shrink-0 rounded-md border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-1 text-[9px] font-bold uppercase tracking-widest text-emerald-300 hover:bg-emerald-500/20 disabled:opacity-40">{busy === s.id ? '…' : '▶ Run'}</button>
                </div>
                <p className="mt-1.5 text-[9px] leading-snug text-inkdim">{s.description}</p>
              </div>
            ))}
            {(status?.scenarios ?? []).length === 0 && <p className="text-xs text-inkdim">Loading scenarios…</p>}
          </div>

          <Panel title="Guided demonstration path">
            <ol className="space-y-1 text-[10px] leading-relaxed text-inkdim">
              {['Scenario 3 (rain + curve) → watch RiskCast score climb and advisory speed fall on the Overview / Map pages.',
                'Scenario 4 (near-miss) → verify the event in Near-Miss Memory; heatmap and hotspot weights update live.',
                'Scenario 5 (crash) → incident goes SUSPECTED → VERIFIED → DISPATCH_PENDING; check Crash Incidents evidence timeline.',
                'Scenario 6 (routing) → AMB-02 is excluded (simulated blockage); suitability engine picks ambulance + trauma facility.',
                'Scenario 8 (false alarm) → open the case, reject with a reason; audit log preserves the decision.',
                'Scenario 7 (network failure) → watch the gateway go offline, messages queue, then sync on restore.'].map((t, i) => (
                <li key={i} className="flex gap-2"><span className="font-mono text-accent">{i + 1}.</span>{t}</li>
              ))}
            </ol>
          </Panel>
        </div>

        <Panel title="Live event feed" className="xl:col-span-2" action={status?.running ? <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-400" /> : <span className="h-2 w-2 rounded-full bg-slate-600" />}>
          <div ref={logRef} className="h-[560px] overflow-y-auto rounded-lg border border-edge bg-shell p-3 font-mono text-[9.5px] leading-relaxed">
            {(status?.log ?? []).length === 0 && <p className="text-inkdim">Event feed is empty. Start a scenario — e.g. “Scenario 5 — Crash detection” at 4× speed.</p>}
            {(status?.log ?? []).map((entry, i) => (
              <p key={i} className="mb-1 border-b border-edge/30 pb-1">
                <span className="text-inkdim/70">{new Date(entry.ts).toLocaleTimeString('en-GB')}</span>{' '}
                <span className={`font-bold uppercase ${KIND_TONE[entry.kind] ?? 'text-slate-400'}`}>[{entry.kind}]</span>{' '}
                <span className="text-ink/90">{entry.message}</span>
              </p>
            ))}
          </div>
        </Panel>
      </div>
    </div>
  );
}
