import { useEffect, useRef, useState } from 'react';
import { useApi } from '../../lib/hooks';
import { Badge, EmptyState, ErrorBanner, Loading, PageHeader, Panel, SimulatedTag } from '../../components/ui';
import { timeAgo } from '../../lib/format';
import { API_BASE, tokenStore } from '../../lib/api';
import type { SensorT } from '../../lib/types';

type Telemetry = { raw_source: string; speed_kmh: number | null; event_type: string; vehicle_track_id: string | null; created_at: string; road_segment_id: string | null };

export default function LiveMonitoring() {
  const { data: telemetry, error, loading, refresh } = useApi<{ telemetry: Telemetry[] }>('/telemetry/latest?limit=40', 5000);
  const { data: sensorData } = useApi<{ sensors: SensorT[]; simulated_count: number }>('/sensors', 10000);
  const [wsEvents, setWsEvents] = useState<string[]>([]);
  const [wsState, setWsState] = useState<'connecting' | 'live' | 'offline'>('connecting');
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    const proto = window.location.protocol === 'https:' ? 'wss' : 'ws';
    const token = tokenStore.get() ?? '';
    const ws = new WebSocket(`${proto}://${window.location.host}${API_BASE}/ws/monitoring?token=${encodeURIComponent(token)}`);
    wsRef.current = ws;
    ws.onopen = () => setWsState('live');
    ws.onclose = () => setWsState('offline');
    ws.onerror = () => setWsState('offline');
    ws.onmessage = (msg) => {
      try {
        const payload = JSON.parse(msg.data as string);
        if (payload.type === 'snapshot') {
          setWsEvents((prev) => [`[${new Date().toLocaleTimeString()}] telemetry total=${payload.telemetry_events_total} · alerts=${payload.alerts?.length ?? 0} · incidents=${payload.incidents?.length ?? 0}${payload.new_alert ? ' · NEW ALERT' : ''}${payload.new_incident ? ' · INCIDENT UPDATE' : ''}`, ...prev].slice(0, 12));
        }
      } catch { /* ignore malformed frame */ }
    };
    return () => { ws.close(); };
  }, []);

  const rows = telemetry?.telemetry ?? [];
  const sensors = sensorData?.sensors ?? [];

  return (
    <div>
      <PageHeader title="Live Road Monitoring"
        description="Realtime telemetry feed from the monitored corridor. In this demo build all readings originate from the simulation engine or seeded sample data."
        right={<><SimulatedTag /><button onClick={refresh} className="rounded-md border border-edge px-2.5 py-1.5 text-[10px] font-bold uppercase tracking-widest text-inkdim hover:text-ink">↻ Refresh</button></>} />
      <ErrorBanner error={error} onRetry={refresh} />

      <div className="grid gap-4 xl:grid-cols-3">
        <Panel title="Live telemetry stream" className="xl:col-span-2">
          {loading && !telemetry ? <Loading /> : (
            <div className="max-h-[430px] overflow-y-auto">
              <table className="min-w-full text-left text-[11px]">
                <thead className="sticky top-0 bg-panel text-[9px] uppercase tracking-widest text-inkdim">
                  <tr><th className="px-2 py-2">Time</th><th className="px-2 py-2">Vehicle</th><th className="px-2 py-2">Speed</th><th className="px-2 py-2">Event</th><th className="px-2 py-2">Source</th></tr>
                </thead>
                <tbody>
                  {rows.map((t, idx) => (
                    <tr key={`${t.created_at}-${idx}`} className="border-t border-edge/60 font-mono">
                      <td className="px-2 py-1.5 text-inkdim">{timeAgo(t.created_at)}</td>
                      <td className="px-2 py-1.5">{t.vehicle_track_id ?? '—'}</td>
                      <td className={`px-2 py-1.5 ${(t.speed_kmh ?? 0) > 80 ? 'text-red-400' : ''}`}>{t.speed_kmh?.toFixed(0) ?? '—'} km/h</td>
                      <td className="px-2 py-1.5">{t.event_type}</td>
                      <td className="px-2 py-1.5"><Badge className={t.raw_source === 'real' ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300' : 'border-fuchsia-500/40 bg-fuchsia-500/10 text-fuchsia-300'}>{t.raw_source}</Badge></td>
                    </tr>
                  ))}
                  {rows.length === 0 && <tr><td colSpan={5} className="px-2 py-6 text-center text-inkdim">No telemetry yet — run the Simulation Centre.</td></tr>}
                </tbody>
              </table>
            </div>
          )}
        </Panel>

        <div className="space-y-4">
          <Panel title="WebSocket channel" action={<span className={`h-2 w-2 rounded-full ${wsState === 'live' ? 'bg-emerald-400' : wsState === 'connecting' ? 'bg-amber-400 animate-pulse' : 'bg-red-500'}`} title={`ws: ${wsState}`} />}>
            <p className="text-[10px] uppercase tracking-widest text-inkdim">/api/v1/ws/monitoring — {wsState}</p>
            <div className="mt-2 h-40 overflow-y-auto rounded-lg border border-edge bg-shell p-2 font-mono text-[9px] leading-relaxed text-emerald-300/90">
              {wsEvents.length === 0 ? <p className="text-inkdim">Waiting for first frame…</p> : wsEvents.map((e, i) => <p key={i}>{e}</p>)}
            </div>
          </Panel>

          <Panel title="Gateway status">
            <div className="space-y-1.5">
              {sensors.length === 0 && <EmptyState title="No sensors registered" />}
              {sensors.map((s) => (
                <div key={s.id} className="flex items-center justify-between gap-2 rounded-lg border border-edge bg-panel2 px-2.5 py-1.5">
                  <div className="min-w-0">
                    <p className="truncate font-mono text-[10px] font-bold">{s.code} <span className="font-sans font-normal text-inkdim">· {s.sensor_type}</span></p>
                    <p className="text-[9px] text-inkdim">heartbeat {timeAgo(s.last_heartbeat)}</p>
                  </div>
                  <Badge className={s.status === 'online' ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300' : s.status === 'degraded' ? 'border-amber-400/40 bg-amber-400/10 text-amber-300' : 'border-red-500/40 bg-red-500/10 text-red-300'}>{s.status}</Badge>
                </div>
              ))}
            </div>
          </Panel>
        </div>
      </div>
    </div>
  );
}
