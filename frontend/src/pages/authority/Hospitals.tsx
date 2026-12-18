import { useApi } from '../../lib/hooks';
import { Badge, DataTable, ErrorBanner, Loading, PageHeader, Panel, SimulatedTag, StatCard } from '../../components/ui';
import type { Hospital } from '../../lib/types';

const TRAUMA_TONE: Record<string, string> = {
  I: 'border-cyan-400/40 bg-cyan-400/10 text-cyan-300',
  II: 'border-sky-400/40 bg-sky-400/10 text-sky-300',
  III: 'border-amber-400/40 bg-amber-400/10 text-amber-300',
  none: 'border-slate-600 bg-slate-800/40 text-slate-400',
};

export default function Hospitals() {
  const { data, error, loading, refresh } = useApi<{ hospitals: Hospital[]; simulated_count: number }>('/hospitals', 30000);
  const hospitals = data?.hospitals ?? [];

  return (
    <div>
      <PageHeader title="Hospital Directory"
        description="Trauma capability and ED availability as reported by each facility. Every entry shown here is simulated demonstration data — do not use for any real patient."
        right={<SimulatedTag note="facilities" />} />
      <ErrorBanner error={error} onRetry={refresh} />
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <StatCard label="Facilities on registry" value={hospitals.length} tone="info" />
        <StatCard label="ED available now" value={hospitals.filter((h) => h.ed_available).length} tone="ok" sub="as last reported" />
        <StatCard label="Level I trauma" value={hospitals.filter((h) => h.trauma_capability === 'I').length} tone="info" />
        <StatCard label="Level II trauma" value={hospitals.filter((h) => h.trauma_capability === 'II').length} />
      </div>
      <Panel title="Facility registry" className="mt-4">
        {loading && !data ? <Loading /> : (
          <DataTable<Hospital> rows={hospitals} rowKey={(h) => h.id}
            columns={[
              { key: 'name', header: 'Facility', render: (h) => <div><p className="font-semibold">{h.name}</p><p className="text-[9px] text-inkdim">{h.address}</p></div> },
              { key: 'trauma', header: 'Trauma', render: (h) => <Badge className={TRAUMA_TONE[h.trauma_capability]}>Level {h.trauma_capability}</Badge> },
              { key: 'ed', header: 'ED status', render: (h) => h.ed_available ? <span className="text-emerald-400 text-[10px] font-bold uppercase">Available</span> : <span className="text-red-400 text-[10px] font-bold uppercase">Unavailable</span> },
              { key: 'caps', header: 'Capabilities', render: (h) => <span className="font-mono text-[9px]">{h.capabilities.join(', ') || '—'}</span> },
              { key: 'loc', header: 'Location', render: (h) => `${h.lat.toFixed(4)}, ${h.lng.toFixed(4)}` },
              { key: 'sim', header: 'Origin', render: (h) => <span className="text-[9px] uppercase text-fuchsia-300">{h.is_simulated ? 'simulated' : 'live feed'}</span> },
            ]} />
        )}
      </Panel>
    </div>
  );
}
