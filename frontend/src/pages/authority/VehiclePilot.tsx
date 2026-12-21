import { Link } from 'react-router-dom';
import { Badge, DataTable, EmptyState, ErrorBanner, Loading, Panel, StatCard } from '../../components/ui';
import { useApi } from '../../lib/hooks';
import { timeAgo } from '../../lib/format';
import type { SensorT } from '../../lib/types';

interface Probe { status: 'ok' | 'degraded'; database: { ok: boolean }; timestamp: string }

const link = 'inline-flex rounded-lg border border-cyan-400/40 px-3 py-2 text-sm font-medium text-cyan-300 hover:bg-cyan-400/10';

export default function VehiclePilot() {
  const health = useApi<Probe>('/health', 15000);
  const registry = useApi<{ sensors: SensorT[] }>('/sensors', 15000);
  const units = (registry.data?.sensors ?? []).filter((unit) => unit.sensor_type === 'vehicle');
  const probe = health.error ? null : health.data;
  const healthy = probe?.status === 'ok' && probe.database.ok;

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <section className="rounded-2xl border border-cyan-400/20 bg-panel p-6 sm:p-8">
        <p className="text-xs font-semibold uppercase tracking-[0.25em] text-cyan-300">Integration workspace</p>
        <h1 className="mt-2 text-3xl font-semibold sm:text-4xl">Vehicle Pilot</h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-inkdim">Verify the local service, inspect registered vehicle units, and run the SDK bench check before requesting a controlled pilot.</p>
        <p className="mt-4 rounded-lg border border-amber-400/30 bg-amber-400/10 p-3 text-sm text-amber-200">Bench evaluation only. Registry and service checks do not certify a vehicle, verify sensor accuracy, or authorize road deployment.</p>
      </section>

      <div className="grid gap-3 sm:grid-cols-3">
        <StatCard label="API & database" value={health.loading ? 'Checking…' : !probe ? 'Unavailable' : healthy ? 'Reachable' : 'Degraded'}
          tone={healthy ? 'ok' : 'warn'} sub={probe ? `Checked ${new Date(probe.timestamp).toLocaleTimeString()}` : 'Local readiness probe'} />
        <StatCard label="Simulated vehicles" value={registry.error || !registry.data ? '—' : units.filter((unit) => unit.is_simulated).length} sub="Demo registry entries" />
        <StatCard label="Non-simulated registrations" value={registry.error || !registry.data ? '—' : units.filter((unit) => !unit.is_simulated).length} sub="Registration is not proof of field telemetry" />
      </div>
      <ErrorBanner error={health.error} onRetry={health.refresh} />

      <Panel title="Vehicle registry · auto-refreshes every 15 seconds" action={<Link className={link} to="/authority/sensors">Manage units</Link>}>
        <ErrorBanner error={registry.error} onRetry={registry.refresh} />
        {registry.loading ? <Loading label="Loading vehicle registry…" /> : !registry.error && registry.data && (
          <DataTable rows={units} rowKey={(unit) => unit.id}
            empty={<EmptyState title="No vehicle units registered" hint="Open Manage units to register a simulated vehicle for bench evaluation." />}
            columns={[
              { key: 'code', header: 'Unit code', render: (unit) => <span className="font-mono">{unit.code}</span> },
              { key: 'source', header: 'Registration', render: (unit) => <Badge className="border-edge">{unit.is_simulated ? 'Simulated' : 'Non-simulated'}</Badge> },
              { key: 'status', header: 'Reported status', render: (unit) => unit.status },
              { key: 'heartbeat', header: 'Last heartbeat', render: (unit) => unit.last_heartbeat ? timeAgo(unit.last_heartbeat) : 'Not recorded' },
              { key: 'sdk', header: 'Reported SDK', render: (unit) => unit.firmware || 'Not recorded' },
            ]} />
        )}
      </Panel>

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="01 · Run the bench check">
          <p className="text-sm leading-6 text-inkdim">From the repository root, validate the reference SDK output locally. The command does not send telemetry, require hardware, or contact emergency services.</p>
          <pre className="my-3 overflow-x-auto rounded-lg bg-shell p-3 text-sm text-cyan-300"><code>./scripts/vehicle/bench-check.sh</code></pre>
          <Link className={link} to="/authority/simulation">Open Simulation Centre</Link>
        </Panel>
        <Panel title="02 · Review pilot requirements">
          <p className="mb-3 text-sm leading-6 text-inkdim">Before collecting vehicle data, review the read-only integration design, permissions, calibration evidence, privacy controls, and how to disable or remove the agent.</p>
          <p className="text-sm text-inkdim">Repository guide: <code className="break-all text-ink">docs/oem-bench-evaluation.md</code></p>
        </Panel>
      </div>
    </div>
  );
}
