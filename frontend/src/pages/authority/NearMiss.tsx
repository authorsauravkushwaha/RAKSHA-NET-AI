import { useState } from 'react';
import { useApi } from '../../lib/hooks';
import { Badge, DataTable, EmptyState, ErrorBanner, Loading, PageHeader, Panel, SimulatedTag } from '../../components/ui';
import { severityBadge, timeAgo } from '../../lib/format';
import { post } from '../../lib/api';
import type { NearMissEvent, Hotspot } from '../../lib/types';

export default function NearMiss() {
  const { data, error, loading, refresh } = useApi<{ near_misses: NearMissEvent[]; total: number }>('/near-misses?limit=100', 8000);
  const { data: heatmap } = useApi<{ hotspots: Hotspot[] }>('/near-misses/heatmap', 8000);
  const { data: trends } = useApi<{ by_day: { day: string; count: number }[]; by_type: Record<string, number>; by_severity: Record<string, number> }>('/analytics/near-miss-trends?days=30');
  const [filter, setFilter] = useState('all');
  const [busy, setBusy] = useState<string | null>(null);

  const events = (data?.near_misses ?? []).filter((e) => filter === 'all' || e.severity === filter);

  const verify = async (id: string) => {
    setBusy(id);
    try { await post(`/near-misses/${id}/verify`); await refresh(); } finally { setBusy(null); }
  };

  return (
    <div>
      <PageHeader title="Near-Miss Memory Engine"
        description="Non-crash dangerous interactions — TTC/PET conflicts, sudden braking, close following, dangerous overtakes. Repeated events crystallise into hotspots with advisory intervention recommendations."
        right={<SimulatedTag note="events" />} />
      <ErrorBanner error={error} onRetry={refresh} />

      <div className="grid gap-4 xl:grid-cols-3">
        <Panel title="Detected near-misses" className="xl:col-span-2"
          action={
            <select value={filter} onChange={(e) => setFilter(e.target.value)} className="rounded-md border border-edge bg-panel2 px-2 py-1 text-[10px] uppercase tracking-widest text-inkdim outline-none" aria-label="Filter severity">
              {['all', 'severe', 'high', 'moderate', 'low'].map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
          }>
          {loading && !data ? <Loading /> : (
            <DataTable<NearMissEvent> rows={events} rowKey={(e) => e.id}
              empty={<EmptyState title="No near-miss events" hint="Run Simulation Centre scenario 4 to generate a TTC near-miss demo event." />}
              columns={[
                { key: 'event_type', header: 'Type', render: (e) => <span className="font-mono text-[10px] uppercase">{e.event_type}</span> },
                { key: 'severity', header: 'Severity', render: (e) => <Badge className={severityBadge(e.severity)}>{e.severity}</Badge> },
                { key: 'ttc', header: 'TTC/PET', render: (e) => e.ttc_seconds != null ? `${e.ttc_seconds.toFixed(2)}s` : e.pet_seconds != null ? `${e.pet_seconds.toFixed(2)}s` : '—' },
                { key: 'rel', header: 'Rel. speed', render: (e) => e.relative_speed_kmh != null ? `${e.relative_speed_kmh.toFixed(0)} km/h` : '—' },
                { key: 'vehicles', header: 'Vehicles', render: (e) => `${e.vehicle_a ?? '?'} ↔ ${e.vehicle_b ?? '?'}` },
                { key: 'conf', header: 'Conf.', render: (e) => `${Math.round(e.confidence * 100)}%` },
                { key: 'status', header: 'Verify', render: (e) => e.verification_status === 'verified'
                    ? <span className="text-[10px] font-bold uppercase text-emerald-400">verified</span>
                    : <button disabled={busy === e.id} onClick={() => verify(e.id)} className="rounded border border-edge px-2 py-0.5 text-[9px] font-bold uppercase tracking-widest text-inkdim hover:border-accent hover:text-accent disabled:opacity-50">{busy === e.id ? '…' : 'verify'}</button> },
                { key: 'created_at', header: 'When', render: (e) => timeAgo(e.created_at) },
              ]} />
          )}
        </Panel>

        <div className="space-y-4">
          <Panel title="Hotspot intelligence">
            {(heatmap?.hotspots ?? []).length === 0 && <EmptyState title="No hotspots yet" hint="Hotspots form as repeated near-miss events accumulate on a segment." />}
            <div className="space-y-2">
              {(heatmap?.hotspots ?? []).map((h) => (
                <div key={h.id} className="rounded-lg border border-amber-400/20 bg-amber-400/5 p-2.5">
                  <div className="flex items-center justify-between">
                    <p className="font-mono text-[10px] font-bold text-amber-300">{h.near_miss_count} events · w {h.severity_weight.toFixed(1)}</p>
                    <span className="text-[9px] uppercase tracking-widest text-inkdim">{h.dominant_event_type}</span>
                  </div>
                  <p className="mt-0.5 text-[9px] text-inkdim">@ {h.lat.toFixed(4)}, {h.lng.toFixed(4)} · last {timeAgo(h.last_event_at)}</p>
                  <p className="mt-1 border-t border-amber-400/10 pt-1 text-[9px] leading-snug text-amber-200/80">{h.recommendation}</p>
                </div>
              ))}
            </div>
          </Panel>
          <Panel title="30-day pattern">
            <dl className="grid grid-cols-2 gap-2 text-[10px] text-inkdim">
              {Object.entries(trends?.by_type ?? {}).map(([k, v]) => (
                <div key={k} className="rounded-md border border-edge bg-panel2 px-2 py-1.5"><dt className="uppercase">{k}</dt><dd className="text-base font-bold text-ink">{v}</dd></div>
              ))}
              {Object.keys(trends?.by_type ?? {}).length === 0 && <p>No type data in window.</p>}
            </dl>
          </Panel>
        </div>
      </div>
    </div>
  );
}
