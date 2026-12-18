import { useEffect, useMemo, useState } from 'react';
import { useApi } from '../../lib/hooks';
import { Badge, DataTable, EmptyState, ErrorBanner, Loading, PageHeader, Panel, SimulatedTag } from '../../components/ui';
import { incidentStateBadge, timeAgo, fmtDateTime } from '../../lib/format';
import { post, ApiError } from '../../lib/api';
import type { CrashIncident } from '../../lib/types';

export default function Incidents() {
  const { data, error, loading, refresh } = useApi<{ incidents: CrashIncident[] }>('/incidents?limit=60', 5000);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [note, setNote] = useState('');
  const [reason, setReason] = useState('');
  const [evidenceType, setEvidenceType] = useState<'deceleration' | 'impact' | 'camera' | 'radar' | 'manual_report' | 'connected_vehicle'>('camera');
  const [evidenceConfidence, setEvidenceConfidence] = useState(0.7);
  const [evidenceNote, setEvidenceNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const incidents = data?.incidents ?? [];
  const selected = useMemo(() => incidents.find((i) => i.id === selectedId) ?? null, [incidents, selectedId]);
  useEffect(() => { if (!selectedId && incidents.length > 0) setSelectedId(incidents[0].id); }, [incidents, selectedId]);

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true); setActionError(null);
    try { await fn(); await refresh(); }
    catch (e) { setActionError(e instanceof ApiError ? String(e.detail ?? e.message) : (e as Error).message); }
    finally { setBusy(false); }
  };

  const isOpen = selected && !['RESOLVED', 'FALSE_ALARM'].includes(selected.state);

  return (
    <div>
      <PageHeader title="Crash Incidents — ImpactGuard"
        description="Multi-signal crash verification. A suspected crash NEVER becomes verified without ≥2 independent signals or explicit operator confirmation. Rejections are audit-logged as FALSE_ALARM."
        right={<SimulatedTag note="incidents" />} />
      <ErrorBanner error={error} onRetry={refresh} />

      <div className="grid gap-4 xl:grid-cols-5">
        <Panel title="Incident queue" className="xl:col-span-2">
          {loading && !data ? <Loading /> : (
            <DataTable<CrashIncident> rows={incidents} rowKey={(i) => i.id}
              empty={<EmptyState title="No incidents" hint="Simulation Centre scenario 5 creates a full verified-crash demo." />}
              columns={[
                { key: 'state', header: 'State', render: (i) => (
                    <button onClick={() => setSelectedId(i.id)} className="text-left">
                      <Badge className={incidentStateBadge(i.state)}>{i.state}</Badge>
                    </button>) },
                { key: 'time', header: 'When', render: (i) => timeAgo(i.created_at) },
                { key: 'conf', header: 'Conf.', render: (i) => `${Math.round(i.detection_confidence * 100)}%` },
                { key: 'src', header: 'Source', render: (i) => <span className="text-[10px] uppercase text-inkdim">{i.source}</span> },
              ]} />
          )}
        </Panel>

        <Panel title="Verification console" className="xl:col-span-3">
          {!selected && <EmptyState title="Select an incident" hint="Choose a case from the queue to inspect evidence and act." />}
          {selected && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <Badge className={incidentStateBadge(selected.state)}>{selected.state}</Badge>
                  <p className="mt-1 text-[10px] text-inkdim">ID {selected.id.slice(0, 8)} · @ {selected.lat.toFixed(4)}, {selected.lng.toFixed(4)} · created {fmtDateTime(selected.created_at)}</p>
                </div>
                <p className="text-2xl font-bold tabular-nums text-accent">{Math.round(selected.detection_confidence * 100)}<span className="text-xs text-inkdim">% conf</span></p>
              </div>
              <p className="rounded-lg border border-edge bg-panel2 p-3 text-xs leading-relaxed">{selected.description}</p>

              <div>
                <p className="text-[10px] font-bold uppercase tracking-widest text-inkdim">Evidence timeline ({selected.evidence.length} signal{selected.evidence.length === 1 ? '' : 's'})</p>
                <ol className="mt-2 space-y-2 border-l border-edge pl-4">
                  {selected.evidence.map((e) => (
                    <li key={e.id} className="relative text-[11px]">
                      <span className="absolute -left-[21px] top-1.5 h-2 w-2 rounded-full bg-accent" />
                      <span className="font-mono font-bold uppercase text-cyan-300">{e.signal_type}</span>
                      <span className="text-inkdim"> · {Math.round(e.confidence * 100)}% · {timeAgo(e.created_at)} · {e.source}</span>
                      <br /><code className="text-[9px] text-inkdim/80">{JSON.stringify(e.payload)}</code>
                    </li>
                  ))}
                  {selected.evidence.length === 0 && <li className="text-inkdim">No evidence recorded yet.</li>}
                </ol>
              </div>

              {isOpen && (
                <>
                  {/* Add corroborating evidence */}
                  <div className="rounded-lg border border-edge bg-panel2 p-3">
                    <p className="text-[10px] font-bold uppercase tracking-widest text-inkdim">Record corroborating signal</p>
                    <div className="mt-2 flex flex-wrap items-end gap-2">
                      <select value={evidenceType} onChange={(e) => setEvidenceType(e.target.value as typeof evidenceType)} className="rounded-md border border-edge bg-panel px-2 py-1.5 text-[10px] uppercase outline-none" aria-label="Signal type">
                        {['camera', 'radar', 'deceleration', 'impact', 'manual_report', 'connected_vehicle'].map((s) => <option key={s} value={s}>{s}</option>)}
                      </select>
                      <label className="text-[9px] text-inkdim">confidence {Math.round(evidenceConfidence * 100)}%
                        <input type="range" min={0.1} max={1} step={0.05} value={evidenceConfidence} onChange={(e) => setEvidenceConfidence(Number(e.target.value))} className="block w-28 accent-cyan-400" />
                      </label>
                      <input value={evidenceNote} onChange={(e) => setEvidenceNote(e.target.value)} placeholder="Observation note (optional)" className="min-w-0 flex-1 rounded-md border border-edge bg-panel px-2 py-1.5 text-[10px] outline-none focus:border-accent" />
                      <button disabled={busy} onClick={() => act(() => post(`/incidents/${selected.id}/evidence`, { signal_type: evidenceType, confidence: evidenceConfidence, source: 'simulated', details: evidenceNote ? { note: evidenceNote } : {} })).then(() => setEvidenceNote(''))}
                        className="rounded-md border border-cyan-400/40 bg-cyan-400/10 px-3 py-1.5 text-[10px] font-bold uppercase tracking-widest text-cyan-300 hover:bg-cyan-400/20 disabled:opacity-50">+ Evidence</button>
                    </div>
                  </div>

                  {/* Decision actions */}
                  <div className="flex flex-wrap items-center gap-2 border-t border-edge pt-3">
                    <button disabled={busy} onClick={() => act(() => post(`/incidents/${selected.id}/verify`, { operator_confirmed: true, note: note || 'Operator confirmed via dashboard' }))}
                      className="rounded-md border border-red-500/50 bg-red-500/15 px-3 py-2 text-[10px] font-bold uppercase tracking-widest text-red-300 hover:bg-red-500/25 disabled:opacity-50">✓ Verify (operator)</button>
                    <button disabled={busy} onClick={() => act(() => post(`/incidents/${selected.id}/verify`, { operator_confirmed: false }))}
                      className="rounded-md border border-amber-400/40 bg-amber-400/10 px-3 py-2 text-[10px] font-bold uppercase tracking-widest text-amber-300 hover:bg-amber-400/20 disabled:opacity-50">Re-evaluate signals</button>
                    <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Operator note (optional)" className="min-w-0 flex-1 rounded-md border border-edge bg-panel px-2 py-2 text-[10px] outline-none focus:border-accent" />
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="False-alarm reason (required to reject)" className="min-w-0 flex-1 rounded-md border border-edge bg-panel px-2 py-2 text-[10px] outline-none focus:border-accent" />
                    <button disabled={busy || reason.trim().length < 3} onClick={() => act(() => post(`/incidents/${selected.id}/reject`, { reason })).then(() => setReason(''))}
                      className="rounded-md border border-edge px-3 py-2 text-[10px] font-bold uppercase tracking-widest text-inkdim hover:border-slate-400 hover:text-slate-300 disabled:opacity-40">✗ Reject · FALSE_ALARM</button>
                    <button disabled={busy} onClick={() => act(() => post(`/incidents/${selected.id}/secondary-hazard`))}
                      className="rounded-md border border-orange-500/40 bg-orange-500/10 px-3 py-2 text-[10px] font-bold uppercase tracking-widest text-orange-300 hover:bg-orange-500/20 disabled:opacity-50">⚠ Secondary hazard</button>
                  </div>
                </>
              )}
              {selected.state === 'FALSE_ALARM' && <p className="rounded-lg border border-edge bg-panel2 p-3 text-[11px] text-inkdim">Rejected as FALSE_ALARM: {selected.rejected_reason}. Audit trail preserved.</p>}
              {selected.state === 'RESOLVED' && <p className="rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-3 text-[11px] text-emerald-300">Case resolved{selected.resolved_at ? ` ${fmtDateTime(selected.resolved_at)}` : ''}. Audit trail preserved.</p>}
              {actionError && <p role="alert" className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-[11px] text-red-300">{actionError}</p>}
            </div>
          )}
        </Panel>
      </div>
    </div>
  );
}
