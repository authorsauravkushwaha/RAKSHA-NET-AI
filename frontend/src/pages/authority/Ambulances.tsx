import { useApi } from '../../lib/hooks';
import { Badge, DataTable, ErrorBanner, Loading, PageHeader, Panel, SimulatedTag, StatCard } from '../../components/ui';
import { timeAgo } from '../../lib/format';
import type { Ambulance } from '../../lib/types';

export default function Ambulances() {
  const { data, error, loading, refresh } = useApi<{ ambulances: Ambulance[]; simulated_count: number }>('/ambulances', 8000);
  const ambulances = data?.ambulances ?? [];
  const available = ambulances.filter((a) => a.availability === 'available').length;

  return (
    <div>
      <PageHeader title="Ambulance Monitoring"
        description="Fleet availability and capability. All units in this build are simulated placeholders for integration testing — never real, dispatchable ambulances."
        right={<SimulatedTag note="fleet" />} />
      <ErrorBanner error={error} onRetry={refresh} />
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <StatCard label="Fleet size" value={ambulances.length} tone="info" sub="simulated units" />
        <StatCard label="Available" value={available} tone="ok" />
        <StatCard label="Assigned" value={ambulances.length - available} tone="warn" />
        <StatCard label="Advanced life support" value={ambulances.filter(a => a.vehicle_type === 'advanced').length} />
      </div>
      <Panel title="Fleet registry" className="mt-4">
        {loading && !data ? <Loading /> : (
          <DataTable<Ambulance> rows={ambulances} rowKey={(a) => a.id}
            columns={[
              { key: 'code', header: 'Unit', render: (a) => <span className="font-mono font-bold text-accent">{a.code}</span> },
              { key: 'type', header: 'Type', render: (a) => a.vehicle_type.toUpperCase() },
              { key: 'status', header: 'Availability', render: (a) => <Badge className={a.availability === 'available' ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300' : a.availability === 'assigned' ? 'border-amber-400/40 bg-amber-400/10 text-amber-300' : 'border-red-500/40 bg-red-500/10 text-red-300'}>{a.availability}</Badge> },
              { key: 'resp', header: 'Response', render: (a) => <span className="text-[10px] uppercase">{a.response_status}</span> },
              { key: 'caps', header: 'Capabilities', render: (a) => <span className="font-mono text-[9px]">{a.capabilities.join(', ') || '—'}</span> },
              { key: 'gps', header: 'Last GPS', render: (a) => `${a.lat.toFixed(4)}, ${a.lng.toFixed(4)} · ${timeAgo(a.last_location_update)}` },
              { key: 'sim', header: 'Origin', render: (a) => <span className="text-[9px] uppercase text-fuchsia-300">{a.is_simulated ? 'simulated' : 'real feed'}</span> },
            ]} />
        )}
      </Panel>
    </div>
  );
}
