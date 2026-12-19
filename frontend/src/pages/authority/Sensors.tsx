import { useState } from 'react';
import { useApi } from '../../lib/hooks';
import { Badge, DataTable, EmptyState, ErrorBanner, Loading, PageHeader, Panel, SimulatedTag, StatCard } from '../../components/ui';
import { timeAgo } from '../../lib/format';
import { post, ApiError } from '../../lib/api';
import type { SensorT } from '../../lib/types';

export default function Sensors() {
  const { data, error, loading, refresh } = useApi<{ sensors: SensorT[]; simulated_count: number }>('/sensors', 8000);
  const [form, setForm] = useState({ code: '', name: '', sensor_type: 'camera', lat: '22.3355', lng: '87.3235' });
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const sensors = data?.sensors ?? [];

  const submit = async () => {
    setBusy(true); setFormError(null);
    try {
      await post('/sensors', { ...form, lat: Number(form.lat), lng: Number(form.lng), is_simulated: true });
      setForm({ ...form, code: '', name: '' });
      await refresh();
    } catch (e) {
      setFormError(e instanceof ApiError ? String(e.detail ?? e.message) : (e as Error).message);
    } finally { setBusy(false); }
  };

  return (
    <div>
      <PageHeader title="Sensors, Gateways & In-Vehicle Units"
        description="Fleet registry, heartbeats and failed-message visibility. Sources include roadside sensors, gateways, and in-vehicle software units (cars run the RAKSHA-NET onboard agent as a sensor_type=vehicle edge node). Demo fleet is entirely simulated; is_simulated flags are preserved end-to-end — never relabeled as real."
        right={<SimulatedTag note={`${data?.simulated_count ?? 0}/${sensors.length} simulated`} />} />
      <ErrorBanner error={error} onRetry={refresh} />
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <StatCard label="Gateways/sensors" value={sensors.length} tone="info" />
        <StatCard label="Online" value={sensors.filter((s) => s.status === 'online').length} tone="ok" />
        <StatCard label="Degraded" value={sensors.filter((s) => s.status === 'degraded').length} tone="warn" />
        <StatCard label="Offline" value={sensors.filter((s) => s.status === 'offline').length} tone={sensors.some((s) => s.status === 'offline') ? 'danger' : 'ok'} />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Panel title="Fleet registry" className="xl:col-span-2">
          {loading && !data ? <Loading /> : (
            <DataTable<SensorT> rows={sensors} rowKey={(s) => s.id}
              empty={<EmptyState title="No sensors" />}
              columns={[
                { key: 'code', header: 'Code', render: (s) => <span className="font-mono font-bold">{s.code}</span> },
                { key: 'type', header: 'Type', render: (s) => <span className="uppercase text-[10px]">{s.sensor_type}</span> },
                { key: 'name', header: 'Name', render: (s) => <span className="text-[10px] text-inkdim">{s.name}</span> },
                { key: 'status', header: 'Status', render: (s) => <Badge className={s.status === 'online' ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300' : s.status === 'degraded' ? 'border-amber-400/40 bg-amber-400/10 text-amber-300' : 'border-red-500/40 bg-red-500/10 text-red-300'}>{s.status}</Badge> },
                { key: 'hb', header: 'Heartbeat', render: (s) => timeAgo(s.last_heartbeat) },
                { key: 'fw', header: 'SDK', render: (s) => <span className="font-mono text-[9px]">{s.firmware}</span> },
              ]} />
          )}
        </Panel>

        <Panel title="Register simulated sensor">
          <div className="space-y-2.5">
            {[['code', 'Code (e.g. CAM-WB-009)'], ['name', 'Display name']].map(([k, label]) => (
              <label key={k} className="block text-[9px] font-bold uppercase tracking-widest text-inkdim">{label}
                <input value={(form as Record<string, string>)[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })}
                  className="mt-1 block w-full rounded-md border border-edge bg-panel2 px-2 py-1.5 text-xs font-normal normal-case outline-none focus:border-accent" />
              </label>
            ))}
            <label className="block text-[9px] font-bold uppercase tracking-widest text-inkdim">Type
              <select value={form.sensor_type} onChange={(e) => setForm({ ...form, sensor_type: e.target.value })} className="mt-1 block w-full rounded-md border border-edge bg-panel2 px-2 py-1.5 text-xs normal-case outline-none">
                {['camera', 'radar', 'environment', 'gps', 'gateway', 'vehicle'].map((t) => <option key={t}>{t}</option>)}
              </select>
            </label>
            <div className="grid grid-cols-2 gap-2">
              {[['lat', 'Latitude'], ['lng', 'Longitude']].map(([k, label]) => (
                <label key={k} className="block text-[9px] font-bold uppercase tracking-widest text-inkdim">{label}
                  <input type="number" step="0.0001" value={(form as Record<string, string>)[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} className="mt-1 block w-full rounded-md border border-edge bg-panel2 px-2 py-1.5 font-mono text-xs outline-none" />
                </label>
              ))}
            </div>
            {formError && <p role="alert" className="rounded-md border border-red-500/40 bg-red-500/10 px-2 py-1.5 text-[10px] text-red-300">{formError}</p>}
            <button disabled={busy || !form.code || !form.name} onClick={submit}
              className="w-full rounded-md border border-cyan-400/40 bg-cyan-400/10 py-2 text-[10px] font-bold uppercase tracking-widest text-cyan-300 hover:bg-cyan-400/20 disabled:opacity-50">{busy ? 'Registering…' : '+ Register simulated sensor'}</button>
            <p className="text-[9px] leading-snug text-inkdim">Registered sensors carry <code>is_simulated=true</code>. A car becomes a source by enrolling its onboard compute as a <code>vehicle</code> sensor via <code>scripts/vehicle/provision_vehicle.sh</code> (software enrollment — no flashing).</p>
          </div>
        </Panel>
      </div>
    </div>
  );
}
