import { useApi } from '../../lib/hooks';
import { StatCard, PageHeader, Panel, ErrorBanner, Badge, DataTable, EmptyState, SimulatedTag } from '../../components/ui';
import Reveal from '../../components/Reveal';
import { SkeletonStatGrid } from '../../components/Skeleton';
import WeatherCard from '../../components/WeatherCard';
import AiBrief from '../../components/AiBrief';
import { timeAgo, incidentStateBadge, riskColor } from '../../lib/format';
import { Link } from 'react-router-dom';
import type { CrashIncident, Alert } from '../../lib/types';

interface OverviewResponse {
  window_days: number; monitored_segments: number; current_high_risk_segments: number;
  current_critical_segments: number; high_risk_assessments_window: number;
  near_misses_window: number; incidents_window: number; incidents_verified_window: number;
  false_alarms_window: number; ambulances_available: number; emergency_alerts_window: number;
  measurement_note: string;
}

export default function Overview() {
  const { data, error, loading, refresh } = useApi<OverviewResponse>('/analytics/overview?days=30', 15000);
  const { data: incidents } = useApi<{ incidents: CrashIncident[] }>('/incidents?limit=5', 10000);
  const { data: alerts } = useApi<{ alerts: Alert[] }>('/alerts?unacknowledged=true&limit=5', 10000);

  return (
    <div>
      <PageHeader title="Executive Overview"
        description="Corridor-level command picture for the monitored pilot stretch. All figures derive from stored (largely simulated) events — never from invented statistics."
        right={<SimulatedTag note="pilot data" />} />
      <ErrorBanner error={error} onRetry={refresh} />
      {loading && !data ? <SkeletonStatGrid count={6} /> : data && (
        <Reveal>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
            <StatCard label="Monitored segments" value={data.monitored_segments} tone="info" />
            <StatCard label="High-risk segments" value={data.current_high_risk_segments} tone={data.current_high_risk_segments ? 'warn' : 'ok'} sub="latest assessment" />
            <StatCard label="Critical now" value={data.current_critical_segments} tone={data.current_critical_segments ? 'danger' : 'ok'} sub="latest assessment" />
            <StatCard label="Near-misses · 30d" value={data.near_misses_window} tone="warn" sub="Near-Miss Memory" />
            <StatCard label="Incidents · 30d" value={data.incidents_window} sub={`${data.incidents_verified_window} verified`} tone={data.incidents_window ? 'danger' : 'ok'} />
            <StatCard label="Ambulances ready" value={data.ambulances_available} tone="ok" sub="simulated fleet" />
          </div>
          <p className="mt-2 text-[10px] text-inkdim">{data.measurement_note}</p>
        </Reveal>
      )}

      {/* Live free-API layer: Open-Meteo weather + optional AI shift brief (Groq/Gemini free tier) */}
      <div className="mt-4 grid gap-4 md:grid-cols-2">
        <Reveal delay={120}><WeatherCard /></Reveal>
        <Reveal delay={180}>
          <AiBrief metrics={{
            windowDays: data?.window_days ?? 30,
            incidents: data?.incidents_window ?? 0,
            incidentsVerified: data?.incidents_verified_window ?? 0,
            nearMisses: data?.near_misses_window ?? 0,
            highRisk: data?.current_high_risk_segments ?? 0,
            critical: data?.current_critical_segments ?? 0,
            falseAlarms: data?.false_alarms_window ?? 0,
            ambulancesAvailable: data?.ambulances_available ?? 0,
            alertsUnacknowledged: alerts?.alerts?.length ?? 0,
          }} />
        </Reveal>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-5">
        <Reveal delay={80} className="xl:col-span-3"><Panel title="Recent incidents" className="h-full"
          action={<Link to="/authority/incidents" className="text-[10px] font-bold uppercase tracking-widest text-accent hover:underline">Open incidents →</Link>}>
          <DataTable<CrashIncident>
            rows={incidents?.incidents ?? []}
            rowKey={(i) => i.id}
            empty={<EmptyState title="No incidents recorded" hint="Run Simulation Centre scenario 5 to generate a verified demo incident." />}
            columns={[
              { key: 'state', header: 'State', render: (i) => <Badge className={incidentStateBadge(i.state)}>{i.state}</Badge> },
              { key: 'description', header: 'Summary', render: (i) => <span className="line-clamp-1 max-w-[260px] inline-block align-bottom">{i.description}</span> },
              { key: 'confidence', header: 'Conf.', render: (i) => `${Math.round(i.detection_confidence * 100)}%` },
              { key: 'created_at', header: 'When', render: (i) => timeAgo(i.created_at) },
            ]} />
        </Panel></Reveal>

        <Reveal delay={160} className="xl:col-span-2"><Panel title="Unacknowledged alerts" className="h-full"
          action={<Link to="/authority/alerts" className="text-[10px] font-bold uppercase tracking-widest text-accent hover:underline">All alerts →</Link>}>
          <div className="space-y-2">
            {(alerts?.alerts ?? []).length === 0 && <p className="text-xs text-inkdim">No unacknowledged alerts. Corridor is quiet (simulated feed).</p>}
            {(alerts?.alerts ?? []).map((a) => (
              <div key={a.id} className="rounded-lg border border-edge bg-panel2 p-2">
                <div className="flex items-center justify-between gap-2">
                  <Badge className={a.level === 'critical' ? 'border-red-500/40 bg-red-500/15 text-red-300' : a.level === 'danger' ? 'border-orange-500/40 bg-orange-500/15 text-orange-300' : 'border-amber-400/40 bg-amber-400/10 text-amber-300'}>{a.level}</Badge>
                  <span className="text-[9px] text-inkdim">{timeAgo(a.created_at)}</span>
                </div>
                <p className="mt-1 text-[11px] font-semibold">{a.title}</p>
                <p className="text-[10px] leading-snug text-inkdim line-clamp-2">{a.message}</p>
              </div>
            ))}
          </div>
        </Panel></Reveal>
      </div>

      <Reveal delay={220}>
      <div className="mt-4 grid gap-3 md:grid-cols-3">
        {[
          { step: '1 · PREDICT', text: 'RoadSense watches telemetry; RiskCast scores 0–100 with visible factors and an advisory speed capped at the legal limit.' },
          { step: '2 · LEARN', text: 'Near-Miss Memory records non-crash conflicts (TTC / PET / braking) and builds hotspot intelligence for intervention.' },
          { step: '3 · RESPOND', text: 'ImpactGuard verifies multi-signal crashes; LifeBridge recommends ambulance + trauma facility. Humans dispatch.' },
        ].map((s) => (
          <div key={s.step} className="rounded-xl border border-edge bg-panel p-4">
            <p className="text-[10px] font-bold uppercase tracking-[0.25em] text-accent">{s.step}</p>
            <p className="mt-1.5 text-[11px] leading-relaxed text-inkdim">{s.text}</p>
          </div>
        ))}
      </div>
      </Reveal>
    </div>
  );
}
