import { useApi } from '../../lib/hooks';
import { Badge, ErrorBanner, Loading, PageHeader, Panel, StatCard, SimulatedTag } from '../../components/ui';
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

const CHART_TOOLTIP = { backgroundColor: '#131f38', border: '1px solid #22314f', borderRadius: 8, fontSize: 11, color: '#dbe4f5' } as const;
const PIE_COLORS = ['#22d3ee', '#f59e0b', '#ef4444', '#a3e635', '#818cf8', '#f472b6'];

export default function Analytics() {
  const { data: overview, error, loading, refresh } = useApi<Record<string, number | string>>('/analytics/overview?days=30');
  const { data: nm } = useApi<{ by_day: { day: string; count: number }[]; by_type: Record<string, number>; by_severity: Record<string, number> }>('/analytics/near-miss-trends?days=30');
  const { data: inc } = useApi<{ by_day: { day: string; count: number }[]; by_state: Record<string, number> }>('/analytics/incident-trends?days=30');
  const { data: perf } = useApi<Record<string, number | null | string>>('/analytics/response-performance?days=90');
  // Honesty ledger: proves (or disproves) that any FIELD data exists. A pilot
  // (scripts/pilot/run_pilot.py) is the only thing that flips field_data_present.
  const { data: prov } = useApi<{
    field_data_present: boolean; window_days: number;
    telemetry: { by_source: Record<string, number>; measured: number; simulated_or_estimated: number };
    note: string;
  }>('/analytics/provenance?days=30');

  const typeData = Object.entries(nm?.by_type ?? {}).map(([name, value]) => ({ name, value }));
  const stateData = Object.entries(inc?.by_state ?? {}).map(([name, value]) => ({ name, value }));
  const severityData = Object.entries(nm?.by_severity ?? {}).map(([name, value]) => ({ name, value }));

  return (
    <div>
      <PageHeader title="Analytics & Reports"
        description="Measured metrics only — no lives-saved or crash-reduction inventions. Latency figures derive from stored (simulated) timestamps."
        right={<SimulatedTag note="metrics" />} />
      <ErrorBanner error={error} onRetry={refresh} />
      {loading && !overview ? <Loading /> : overview && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <StatCard label="Near-miss freq · 30d" value={String(overview.near_misses_window)} tone="warn" />
          <StatCard label="Incidents · 30d" value={String(overview.incidents_window)} tone="danger" />
          <StatCard label="Verified · 30d" value={String(overview.incidents_verified_window)} tone="info" />
          <StatCard label="False alarms · 30d" value={String(overview.false_alarms_window)} sub="audit-preserved" />
        </div>
      )}

      <Panel title="Field data & pilot readiness" className="mt-4">
        <div className="flex flex-wrap items-center gap-3 text-[11px]">
          <Badge className={prov?.field_data_present
            ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
            : 'border-red-500/40 bg-red-500/10 text-red-300'}>
            {prov?.field_data_present ? 'FIELD DATA PRESENT' : 'ZERO FIELD DATA'}
          </Badge>
          <span className="text-inkdim">measured telemetry rows · 30d: <span className="font-mono font-bold text-ink">{prov?.telemetry.measured ?? 0}</span></span>
          <span className="text-inkdim">simulated / estimated: <span className="font-mono font-bold text-ink">{prov?.telemetry.simulated_or_estimated ?? 0}</span></span>
        </div>
        <p className="mt-2 text-[10px] text-inkdim">{prov?.note}</p>
        <p className="mt-1 text-[10px] text-amber-300/90">
          Until a site pilot runs (scripts/pilot/run_pilot.py, per docs/pilot-protocol.md), this deployment
          describes the simulation only. No crash- or casualty-reduction claim is possible.
        </p>
      </Panel>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Panel title="Near-miss frequency by day">
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={nm?.by_day ?? []} margin={{ left: -18, right: 4 }}>
              <CartesianGrid stroke="#22314f" strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="day" tick={{ fontSize: 9, fill: '#8b9bb8' }} tickFormatter={(d) => String(d).slice(5)} />
              <YAxis allowDecimals={false} tick={{ fontSize: 9, fill: '#8b9bb8' }} />
              <Tooltip contentStyle={CHART_TOOLTIP} cursor={{ fill: 'rgba(34,211,238,0.06)' }} />
              <Bar dataKey="count" name="Near-misses" fill="#f59e0b" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </Panel>

        <Panel title="Incidents by day">
          <ResponsiveContainer width="100%" height={220}>
            <LineChart data={inc?.by_day ?? []} margin={{ left: -18, right: 4 }}>
              <CartesianGrid stroke="#22314f" strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="day" tick={{ fontSize: 9, fill: '#8b9bb8' }} tickFormatter={(d) => String(d).slice(5)} />
              <YAxis allowDecimals={false} tick={{ fontSize: 9, fill: '#8b9bb8' }} />
              <Tooltip contentStyle={CHART_TOOLTIP} cursor={{ stroke: '#22d3ee', strokeDasharray: '4 4' }} />
              <Line type="monotone" dataKey="count" name="Incidents" stroke="#ef4444" strokeWidth={2.2} dot={{ r: 2.5 }} />
            </LineChart>
          </ResponsiveContainer>
        </Panel>

        <Panel title="Near-miss types (30d)">
          {typeData.length === 0 ? <p className="text-xs text-inkdim">No near-miss data in window.</p> : (
            <ResponsiveContainer width="100%" height={220}>
              <PieChart>
                <Pie data={typeData} dataKey="value" nameKey="name" cx="50%" cy="50%" innerRadius={52} outerRadius={78} paddingAngle={3}>
                  {typeData.map((entry, i) => <Cell key={entry.name} fill={PIE_COLORS[i % PIE_COLORS.length]} />)}
                </Pie>
                <Legend wrapperStyle={{ fontSize: 10 }} />
                <Tooltip contentStyle={CHART_TOOLTIP} />
              </PieChart>
            </ResponsiveContainer>
          )}
        </Panel>

        <Panel title="Incident states & near-miss severity (30d)">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <p className="mb-1 text-[9px] uppercase tracking-widest text-inkdim">By incident state</p>
              {stateData.length === 0 ? <p className="text-xs text-inkdim">No incidents in window.</p> : stateData.map((s) => (
                <div key={s.name} className="flex items-center justify-between border-b border-edge/60 py-1 text-[10px]"><span>{s.name}</span><span className="font-mono font-bold">{s.value}</span></div>
              ))}
            </div>
            <div>
              <p className="mb-1 text-[9px] uppercase tracking-widest text-inkdim">By near-miss severity</p>
              {severityData.length === 0 ? <p className="text-xs text-inkdim">No near-miss data in window.</p> : severityData.map((s) => (
                <div key={s.name} className="flex items-center justify-between border-b border-edge/60 py-1 text-[10px]"><span>{s.name}</span><span className="font-mono font-bold">{s.value}</span></div>
              ))}
            </div>
          </div>
          {perf && (
            <div className="mt-3 border-t border-edge pt-3">
              <p className="text-[9px] uppercase tracking-widest text-inkdim">Response performance (90d)</p>
              <div className="mt-1.5 grid grid-cols-2 gap-2 text-[10px] sm:grid-cols-4">
                <div><p className="text-inkdim">Detect→Ack</p><p className="text-sm font-bold">{perf.avg_detection_to_ack_minutes != null ? `${perf.avg_detection_to_ack_minutes} min` : '—'}</p></div>
                <div><p className="text-inkdim">Detect→Resolved</p><p className="text-sm font-bold">{perf.avg_detection_to_resolution_minutes != null ? `${perf.avg_detection_to_resolution_minutes} min` : '—'}</p></div>
                <div><p className="text-inkdim">Assignments</p><p className="text-sm font-bold">{String(perf.assignments_total ?? 0)}</p></div>
                <div><p className="text-inkdim">False-alarm rate</p><p className="text-sm font-bold">{perf.false_alarm_rate != null ? `${Math.round(Number(perf.false_alarm_rate) * 100)}%` : '—'}</p></div>
              </div>
              <p className="mt-2 text-[9px] text-inkdim/80">{String(perf.measurement_note)}</p>
            </div>
          )}
        </Panel>
      </div>
    </div>
  );
}
