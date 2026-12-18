import { useApi } from '../../lib/hooks';
import { Badge, ErrorBanner, Loading, PageHeader, Panel, StatCard, SimulatedTag } from '../../components/ui';

interface Component { component: string; status: 'healthy' | 'degraded' | 'down'; details: Record<string, unknown> }
interface HealthResponse { components: Component[]; recent_activity: Record<string, number> }

export default function SystemHealth() {
  const { data, error, loading, refresh } = useApi<HealthResponse>('/system/health', 10000);
  const tone = (s: string) => s === 'healthy' ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300' : s === 'degraded' ? 'border-amber-400/40 bg-amber-400/10 text-amber-300' : 'border-red-500/40 bg-red-500/10 text-red-300';

  return (
    <div>
      <PageHeader title="System Health"
        description="Live component probes, fleet status and data-plane counters. Demo deployment — probes report simulated fleet truth."
        right={<SimulatedTag note="probes" />} />
      <ErrorBanner error={error} onRetry={refresh} />
      {loading && !data ? <Loading /> : data && (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {Object.entries(data.recent_activity).slice(0, 4).map(([k, v]) => <StatCard key={k} label={k.replace(/_/g, ' ')} value={v} tone="info" />)}
          </div>
          <Panel title="Component status" className="mt-4">
            <div className="grid gap-2 sm:grid-cols-2">
              {data.components.map((c) => (
                <div key={c.component} className="rounded-lg border border-edge bg-panel2 p-3">
                  <div className="flex items-center justify-between gap-2">
                    <p className="font-mono text-[11px] font-bold uppercase">{c.component}</p>
                    <Badge className={tone(c.status)}>{c.status}</Badge>
                  </div>
                  <pre className="mt-2 whitespace-pre-wrap font-mono text-[9px] text-inkdim">{JSON.stringify(c.details, null, 1)}</pre>
                </div>
              ))}
            </div>
          </Panel>
        </>
      )}
    </div>
  );
}
