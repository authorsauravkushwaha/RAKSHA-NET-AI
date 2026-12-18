import { useEffect, useMemo, useState } from 'react';
import { useApi } from '../../lib/hooks';
import { Badge, EmptyState, ErrorBanner, Loading, PageHeader, Panel, SimulatedTag } from '../../components/ui';
import { incidentStateBadge, fmtDateTime } from '../../lib/format';
import { api, ApiError } from '../../lib/api';
import type { Ambulance, CrashIncident, EmergencyAssignment, Hospital, HospitalScore } from '../../lib/types';

interface RecommendResponse {
  assignment: EmergencyAssignment;
  ambulance: Ambulance | null;
  ambulance_route: { provider: string; live: boolean; distance_km: number; duration_min: number } | null;
  hospital_scores: HospitalScore[];
  disclaimer: string;
}

interface TrackingResponse {
  incident: CrashIncident;
  assignments: EmergencyAssignment[];
  timeline: { ts: string; event: string }[];
  evidence_count: number;
}

export default function EmergencyResponse() {
  const { data, error, loading, refresh } = useApi<{ incidents: CrashIncident[] }>('/incidents?limit=40', 5000);
  const { data: ambData } = useApi<{ ambulances: Ambulance[] }>('/ambulances', 8000);
  const { data: hospData } = useApi<{ hospitals: Hospital[] }>('/hospitals');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [requiredCaps, setRequiredCaps] = useState('ct_scan');
  const [recommendation, setRecommendation] = useState<RecommendResponse | null>(null);
  const [selectedAmb, setSelectedAmb] = useState<string>('');
  const [selectedHosp, setSelectedHosp] = useState<string>('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [tracking, setTracking] = useState<TrackingResponse | null>(null);

  const active = useMemo(() => (data?.incidents ?? []).filter((i) => ['VERIFIED', 'DISPATCH_PENDING', 'ACKNOWLEDGED', 'RESPONDING'].includes(i.state)), [data]);
  const selected = useMemo(() => (data?.incidents ?? []).find((i) => i.id === selectedId) ?? null, [data, selectedId]);
  useEffect(() => { if (!selectedId && active.length) setSelectedId(active[0].id); }, [active, selectedId]);

  const refreshTracking = async (id: string) => {
    try { setTracking(await api<TrackingResponse>(`/emergency/${id}/tracking`)); } catch { setTracking(null); }
  };
  useEffect(() => { if (selectedId) refreshTracking(selectedId); }, [selectedId, data]);

  const runRecommend = async () => {
    if (!selectedId) return;
    setBusy(true); setActionError(null);
    try {
      const caps = requiredCaps.split(',').map((s) => s.trim()).filter(Boolean);
      const res = await api<RecommendResponse>('/emergency/recommend', { method: 'POST', body: JSON.stringify({ incident_id: selectedId, required_capabilities: caps }) });
      setRecommendation(res);
      setSelectedAmb(res.ambulance?.id ?? '');
      setSelectedHosp(res.hospital_scores.find((h) => h.suitable)?.hospital_id ?? '');
      await refresh();
    } catch (e) {
      setActionError(e instanceof ApiError ? String(e.detail ?? e.message) : (e as Error).message);
    } finally { setBusy(false); }
  };

  const runAssign = async () => {
    if (!selectedId || !selectedAmb) return;
    setBusy(true); setActionError(null);
    try {
      await api('/emergency/assign', { method: 'POST', body: JSON.stringify({ incident_id: selectedId, ambulance_id: selectedAmb, hospital_id: selectedHosp || undefined, note }) });
      setNote('');
      await refresh(); await refreshTracking(selectedId);
    } catch (e) {
      setActionError(e instanceof ApiError ? String(e.detail ?? e.message) : (e as Error).message);
    } finally { setBusy(false); }
  };

  const closeCase = async () => {
    if (!selectedId) return;
    setBusy(true); setActionError(null);
    try { await api(`/emergency/${selectedId}/close`, { method: 'POST' }); await refresh(); await refreshTracking(selectedId); }
    catch (e) { setActionError(e instanceof ApiError ? String(e.detail ?? e.message) : (e as Error).message); }
    finally { setBusy(false); }
  };

  const ambulances = ambData?.ambulances ?? [];
  const hospitals = hospData?.hospitals ?? [];

  return (
    <div>
      <PageHeader title="Emergency Response Centre — LifeBridge AI"
        description="Turn verified crash intelligence into coordinated (simulated) response. Recommendations are decision support; a dispatcher always decides. No real emergency service is ever contacted."
        right={<SimulatedTag note="response" />} />
      <ErrorBanner error={error} onRetry={refresh} />

      <div className="grid gap-4 xl:grid-cols-5">
        <Panel title="Active verified cases" className="xl:col-span-2">
          {loading && !data ? <Loading /> : (
            <div className="space-y-2">
              {active.length === 0 && <EmptyState title="No cases awaiting response" hint="Verify an incident in Crash Incidents, or run Simulation Centre scenarios 5–6." />}
              {active.map((i) => (
                <button key={i.id} onClick={() => { setSelectedId(i.id); setRecommendation(null); }}
                  className={`w-full rounded-lg border p-3 text-left transition-colors ${selectedId === i.id ? 'border-cyan-400/50 bg-cyan-400/5' : 'border-edge bg-panel2 hover:border-edge2'}`}>
                  <div className="flex items-center justify-between gap-2">
                    <Badge className={incidentStateBadge(i.state)}>{i.state}</Badge>
                    <span className="font-mono text-[9px] text-inkdim">{i.id.slice(0, 8)}</span>
                  </div>
                  <p className="mt-1.5 line-clamp-2 text-[10px] leading-snug">{i.description}</p>
                  <p className="mt-1 text-[9px] text-inkdim">@ {i.lat.toFixed(4)},{i.lng.toFixed(4)} · conf {Math.round(i.detection_confidence * 100)}% · {i.vehicles_involved ?? '?'} vehicles</p>
                </button>
              ))}
            </div>
          )}
        </Panel>

        <Panel title="Response recommendation & dispatch" className="xl:col-span-3">
          {!selected && <EmptyState title="Select a case" hint="Choose a verified incident to generate a LifeBridge recommendation." />}
          {selected && (
            <div className="space-y-4">
              <div className="rounded-lg border border-red-500/30 bg-red-500/5 p-3 text-[11px]">
                <p className="font-bold uppercase tracking-widest text-red-300">Verified incident — {selected.state}</p>
                <p className="mt-1 text-inkdim">{selected.description}</p>
              </div>

              <div className="flex flex-wrap items-end gap-2">
                <label className="text-[9px] uppercase tracking-widest text-inkdim">Required capabilities
                  <input value={requiredCaps} onChange={(e) => setRequiredCaps(e.target.value)} className="mt-1 block w-56 rounded-md border border-edge bg-panel2 px-2 py-1.5 font-mono text-[10px] outline-none focus:border-accent" placeholder="ct_scan, ventilator" />
                </label>
                <button disabled={busy} onClick={runRecommend} className="rounded-md border border-cyan-400/40 bg-cyan-400/10 px-4 py-2 text-[10px] font-bold uppercase tracking-widest text-cyan-300 hover:bg-cyan-400/20 disabled:opacity-50">{busy ? 'Computing…' : '▶ Run LifeBridge recommendation'}</button>
              </div>

              {recommendation && (
                <div className="space-y-3">
                  <div className="rounded-lg border border-edge bg-panel2 p-3">
                    <p className="text-[9px] font-bold uppercase tracking-widest text-inkdim">Ambulance ({recommendation.ambulance_route?.provider ?? 'n/a'}{recommendation.ambulance_route?.live ? ' · LIVE GPS' : ' · simulated estimate'})</p>
                    <p className="mt-1 text-xs">{recommendation.ambulance ? <><b>{recommendation.ambulance.code}</b> · ETA {recommendation.ambulance_route?.duration_min?.toFixed(1)} min · {recommendation.ambulance_route?.distance_km?.toFixed(1)} km · type {recommendation.ambulance.vehicle_type}</> : 'No available ambulance — escalate manually'}</p>
                  </div>
                  <div>
                    <p className="text-[9px] font-bold uppercase tracking-widest text-inkdim">Hospital suitability (NOT nearest-wins: ETA 40% · trauma 30% · ED 20% · capability 10%)</p>
                    <div className="mt-1.5 space-y-1.5">
                      {recommendation.hospital_scores.map((h) => (
                        <div key={h.hospital_id} className={`rounded-lg border p-2 text-[10px] ${h.suitable ? 'border-edge bg-panel2' : 'border-slate-700 bg-slate-900/40 opacity-70'}`}>
                          <div className="flex items-center justify-between gap-2">
                            <label className="flex min-w-0 cursor-pointer items-center gap-2">
                              <input type="radio" name="hospital" disabled={!h.suitable} checked={selectedHosp === h.hospital_id} onChange={() => setSelectedHosp(h.hospital_id)} className="accent-cyan-400" />
                              <span className="truncate font-semibold">{h.name}</span>
                            </label>
                            <span className="shrink-0 font-mono">{h.suitable ? `suit ${(h.suitability * 100).toFixed(0)} · ${h.eta_minutes.toFixed(0)} min` : 'REJECTED'}</span>
                          </div>
                          {h.suitable
                            ? <p className="mt-0.5 pl-6 text-[9px] text-inkdim">{h.reasons.join(' · ')} · provider {h.routing_provider}{h.route_live ? ' (live)' : ' (simulated estimate)'}</p>
                            : <p className="mt-0.5 pl-6 text-[9px] text-red-300/80">{h.rejections.join(' · ')}</p>}
                        </div>
                      ))}
                    </div>
                  </div>
                  <p className="rounded-md border border-fuchsia-500/30 bg-fuchsia-500/5 px-2 py-1.5 text-[9px] leading-snug text-fuchsia-300">{recommendation.disclaimer}</p>
                </div>
              )}

              <div className="flex flex-wrap items-end gap-2 border-t border-edge pt-3">
                <label className="text-[9px] uppercase tracking-widest text-inkdim">Ambulance
                  <select value={selectedAmb} onChange={(e) => setSelectedAmb(e.target.value)} className="mt-1 block rounded-md border border-edge bg-panel2 px-2 py-1.5 text-[10px] outline-none">
                    <option value="">Select unit…</option>
                    {ambulances.filter((a) => a.availability === 'available').map((a) => <option key={a.id} value={a.id}>{a.code} · {a.vehicle_type}</option>)}
                  </select>
                </label>
                <label className="min-w-0 flex-1 text-[9px] uppercase tracking-widest text-inkdim">Dispatcher note
                  <input value={note} onChange={(e) => setNote(e.target.value)} className="mt-1 block w-full rounded-md border border-edge bg-panel2 px-2 py-1.5 text-[10px] normal-case outline-none focus:border-accent" placeholder="Override rationale / dispatcher instructions…" />
                </label>
                <button disabled={busy || !selectedAmb} onClick={runAssign} className="rounded-md border border-emerald-500/50 bg-emerald-500/15 px-4 py-2 text-[10px] font-bold uppercase tracking-widest text-emerald-300 hover:bg-emerald-500/25 disabled:opacity-50">✓ Assign (simulated)</button>
                <button disabled={busy} onClick={closeCase} className="rounded-md border border-edge px-4 py-2 text-[10px] font-bold uppercase tracking-widest text-inkdim hover:text-ink disabled:opacity-50">■ Close case</button>
              </div>
              {actionError && <p role="alert" className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-[11px] text-red-300">{actionError}</p>}

              {tracking && (
                <div>
                  <p className="text-[9px] font-bold uppercase tracking-widest text-inkdim">Response timeline</p>
                  <ol className="mt-1.5 space-y-1 border-l border-edge pl-4 text-[10px] text-inkdim">
                    {tracking.timeline.map((t, i) => <li key={i} className="relative"><span className="absolute -left-[19px] top-1.5 h-1.5 w-1.5 rounded-full bg-cyan-400" /><span className="text-ink">{t.event}</span><br /><span className="text-[8px]">{fmtDateTime(t.ts)}</span></li>)}
                  </ol>
                </div>
              )}
            </div>
          )}
        </Panel>
      </div>
    </div>
  );
}
