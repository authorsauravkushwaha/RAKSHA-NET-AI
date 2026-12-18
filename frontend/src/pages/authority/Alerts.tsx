import { useState } from 'react';
import { useApi } from '../../lib/hooks';
import { Badge, DataTable, EmptyState, ErrorBanner, Loading, PageHeader, Panel, SimulatedTag } from '../../components/ui';
import { alertLevelBadge, timeAgo } from '../../lib/format';
import { post } from '../../lib/api';
import type { Alert } from '../../lib/types';

export default function Alerts() {
  const { data, error, loading, refresh } = useApi<{ alerts: Alert[] }>('/alerts?limit=150', 5000);
  const [level, setLevel] = useState('all');
  const [busy, setBusy] = useState<string | null>(null);

  const alerts = (data?.alerts ?? []).filter((a) => level === 'all' || a.level === level);
  const ack = async (id: string) => { setBusy(id); try { await post(`/alerts/${id}/ack`, { acknowledged: true }); await refresh(); } finally { setBusy(null); } };

  return (
    <div>
      <PageHeader title="Alert Management"
        description="Every alert carries level, audience and linked segment/incident. Signage and PA delivery is stubbed — in-app delivery is live. Nothing here pages a real responder."
        right={<SimulatedTag note="alerts" />} />
      <ErrorBanner error={error} onRetry={refresh} />
      <div className="mb-3 flex flex-wrap items-center gap-2">
        {['all', 'critical', 'danger', 'caution', 'info'].map((l) => (
          <button key={l} onClick={() => setLevel(l)}
            className={`rounded-md border px-2.5 py-1.5 text-[10px] font-bold uppercase tracking-widest ${level === l ? 'border-cyan-400/40 bg-cyan-400/10 text-cyan-300' : 'border-edge text-inkdim hover:text-ink'}`}>{l}</button>
        ))}
      </div>
      <Panel title={`Alerts (${alerts.length})`}>
        {loading && !data ? <Loading /> : (
          <DataTable<Alert> rows={alerts} rowKey={(a) => a.id}
            empty={<EmptyState title="No alerts" hint="Simulation scenarios generate warning/danger alerts." />}
            columns={[
              { key: 'level', header: 'Level', render: (a) => <Badge className={alertLevelBadge(a.level)}>{a.level}</Badge> },
              { key: 'title', header: 'Alert', render: (a) => <div className="max-w-md"><p className="font-semibold leading-snug">{a.title}</p><p className="text-[10px] font-normal leading-snug text-inkdim line-clamp-2">{a.message}</p></div> },
              { key: 'audience', header: 'Audience', render: (a) => <span className="text-[10px] uppercase text-inkdim">{a.audience}</span> },
              { key: 'created', header: 'When', render: (a) => timeAgo(a.created_at) },
              { key: 'ack', header: 'State', render: (a) => a.acknowledged
                  ? <span className="text-[10px] font-bold uppercase text-emerald-400">acked</span>
                  : <button disabled={busy === a.id} onClick={() => ack(a.id)} className="rounded border border-edge px-2 py-0.5 text-[9px] font-bold uppercase tracking-widest text-inkdim hover:border-accent hover:text-accent disabled:opacity-50">{busy === a.id ? '…' : 'ack'}</button> },
            ]} />
        )}
      </Panel>
    </div>
  );
}
