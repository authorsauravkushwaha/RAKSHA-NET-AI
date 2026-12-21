import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { post } from '../lib/api';
import { useApi } from '../lib/hooks';
import { ErrorBanner, Panel } from '../components/ui';

const precautions: Record<string, [string, string]> = {
  flooding: ['Flooding', 'Never drive into floodwater. Turn back safely and follow official diversions.'],
  poor_visibility: ['Poor visibility', 'Use low beams, slow down smoothly and increase your following distance. If you cannot see far enough to stop safely, pull off the road at a safe location.'],
  obstruction: ['Obstruction', 'Slow early, leave space and avoid sudden swerves. Follow police or road crew directions.'],
  road_damage: ['Road damage', 'Reduce speed before reaching damaged pavement. Do not swerve into another lane to avoid it.'],
  roadworks: ['Roadworks', 'Follow temporary signs and flaggers. Keep extra distance and merge only when safe.'],
};
const gatewayCategories = { power_cut: 'Power cut / restart', resource_measurement: 'Resource measurements', adapter_issue: 'Signal adapter issue', other: 'Other validation evidence' };
const control = 'mt-1 block w-full rounded-lg border border-edge bg-panel2 p-2 text-sm text-ink';
const button = 'rounded-lg border border-cyan-400/40 bg-cyan-400/10 px-3 py-2 text-sm font-semibold text-cyan-200 disabled:opacity-50';
interface Advisory { id: string; category: string; lat: number; lng: number; summary: string; expires_at: string }

export default function OdishaSafety() {
  const { data, error, loading, refresh } = useApi<{ reports: Advisory[] }>('/field-reports/active', 15000);
  const host = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const pins = useRef<L.LayerGroup | null>(null);
  const selected = useRef<L.CircleMarker | null>(null);
  const [kind, setKind] = useState<'road' | 'gateway'>('road');
  const [category, setCategory] = useState('flooding');
  const [lat, setLat] = useState('');
  const [lng, setLng] = useState('');
  const [location, setLocation] = useState('');
  const [details, setDetails] = useState('');
  const [urgent, setUrgent] = useState(false);
  const [receipt, setReceipt] = useState('');
  const [failure, setFailure] = useState('');
  const [busy, setBusy] = useState(false);
  const [filter, setFilter] = useState('');
  const reports = error ? [] : (data?.reports ?? []).filter((r) => (!filter || r.category === filter) && Date.parse(r.expires_at) > Date.now());

  useEffect(() => {
    const instance = L.map(host.current!, { scrollWheelZoom: false }).fitBounds([[17.7, 81.3], [22.65, 87.65]]);
    map.current = instance;
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>' }).addTo(instance);
    pins.current = L.layerGroup().addTo(instance);
    instance.on('click', ({ latlng }: L.LeafletMouseEvent) => { setLat(latlng.lat.toFixed(5)); setLng(latlng.lng.toFixed(5)); });
    return () => { instance.remove(); map.current = null; pins.current = null; selected.current = null; };
  }, []);

  useEffect(() => {
    pins.current?.clearLayers();
    if (error) return;
    for (const r of data?.reports ?? []) {
      if ((filter && filter !== r.category) || Date.parse(r.expires_at) <= Date.now() || !pins.current) continue;
      const text = document.createElement('span');
      text.textContent = `${precautions[r.category]?.[0] ?? r.category}: ${r.summary}`;
      L.circleMarker([r.lat, r.lng], { color: '#fbbf24', fillOpacity: 0.8, radius: 8 }).bindPopup(text).addTo(pins.current);
    }
  }, [data, error, filter]);

  useEffect(() => {
    selected.current?.remove();
    if (kind === 'road' && lat && lng && map.current && Number.isFinite(Number(lat)) && Number.isFinite(Number(lng)) && Math.abs(Number(lat)) <= 90 && Math.abs(Number(lng)) <= 180) {
      selected.current = L.circleMarker([Number(lat), Number(lng)], { color: '#22d3ee', radius: 7, interactive: false }).addTo(map.current);
    }
  }, [lat, lng, kind]);

  async function submit(e: FormEvent) {
    e.preventDefault(); setBusy(true); setFailure(''); setReceipt('');
    try {
      const result = await post<{ id: string }>('/field-reports', { kind, category, location, details, urgent,
        ...(kind === 'road' ? { lat: Number(lat), lng: Number(lng) } : {}) });
      setReceipt(result.id); setDetails(''); setLocation(''); setUrgent(false);
    } catch (e) { setFailure(e instanceof Error ? e.message : 'Submission failed'); }
    finally { setBusy(false); }
  }

  return <main className="min-h-screen bg-shell p-4 text-ink sm:p-8">
    <div className="mx-auto max-w-7xl space-y-5">
      <header className="rounded-2xl border border-edge bg-panel p-5 sm:p-7">
        <Link className="float-right text-sm text-cyan-300" to="/login">Staff sign in</Link>
        <p className="text-xs uppercase tracking-widest text-cyan-300">RAKSHA-NET · public safety desk</p>
        <h1 className="my-2 text-3xl font-semibold">Odisha Road Safety &amp; Field Reporting</h1>
        <p className="text-sm text-inkdim">Explore the statewide road basemap, check time-limited reviewed advisories, or submit road hazards and gateway validation evidence without an account.</p>
        <p className="mt-3 rounded-lg border border-amber-400/30 bg-amber-400/10 p-3 text-sm text-amber-200">Use only when safely parked. For immediate danger, call 112. Reports are queued for human review; this site does not dispatch help or guarantee an immediate response.</p>
      </header>
      <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Panel title="Statewide map · reviewed advisories">
          <label className="mb-3 block text-sm">Filter hazards<select className={control} value={filter} onChange={e => setFilter(e.target.value)}><option value="">All categories</option>{Object.entries(precautions).map(([key, [label]]) => <option key={key} value={key}>{label}</option>)}</select></label>
          <div ref={host} className="relative z-0 h-[420px] rounded-lg bg-panel2" aria-label="Odisha road map" />
          <p className="my-2 text-xs text-inkdim">Amber pins: reviewed reports. Cyan pin: your draft. Click the map or enter coordinates below. Basemap coverage does not imply hazard monitoring coverage.</p>
          <ErrorBanner error={error} onRetry={refresh} />
          {loading && <p>Loading advisories…</p>}
          {!loading && !error && reports.length === 0 && <p className="text-sm text-inkdim">No active reviewed advisories match. Unreported roads may still be hazardous.</p>}
          <ul className="space-y-2">{reports.map(r => <li key={r.id} className="rounded-lg border border-edge p-3 text-sm">
            <button className="font-semibold text-cyan-300" onClick={() => map.current?.setView([r.lat, r.lng], 15)}>{precautions[r.category]?.[0]} · show pin</button>
            <p>{r.summary}</p><p className="text-xs text-inkdim">Expires {new Date(r.expires_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })} IST</p>
          </li>)}</ul>
        </Panel>
        <Panel title="Submit an observation">
          <form className="space-y-3 text-sm" onSubmit={submit}>
            <label className="block">Report type<select className={control} value={kind} onChange={e => { const next = e.target.value as typeof kind; setKind(next); setCategory(next === 'road' ? 'flooding' : 'power_cut'); }}><option value="road">Road hazard in Odisha</option><option value="gateway">Gateway validation evidence</option></select></label>
            <label className="block">Category<select className={control} value={category} onChange={e => setCategory(e.target.value)}>{Object.entries(kind === 'road' ? Object.fromEntries(Object.entries(precautions).map(([k, [v]]) => [k, v])) : gatewayCategories).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
            <label className="block">{kind === 'road' ? 'District, road and nearby landmark' : 'Gateway model and OS / build'}<input className={control} required minLength={3} maxLength={120} value={location} onChange={e => setLocation(e.target.value)} /></label>
            {kind === 'road' && <div className="grid grid-cols-2 gap-2"><label>Latitude<input className={control} type="number" step="any" min="17.7" max="22.65" required value={lat} onChange={e => setLat(e.target.value)} /></label><label>Longitude<input className={control} type="number" step="any" min="81.3" max="87.65" required value={lng} onChange={e => setLng(e.target.value)} /></label></div>}
            <label className="block">What did you observe?<textarea className={control} rows={4} required minLength={10} maxLength={1000} value={details} onChange={e => setDetails(e.target.value)} placeholder={kind === 'gateway' ? 'Test time, setup, measurements with units and results; cite an approved evidence reference if available.' : 'When observed, direction of travel and affected lanes.'} /></label>
            <p className="text-xs text-inkdim">Do not include names, contact information, plates, VINs, passwords or raw logs. Gateway evidence stays in the review queue.</p>
            <label className="flex gap-2"><input type="checkbox" checked={urgent} onChange={e => setUrgent(e.target.checked)} /> Flag for urgent review</label>
            <button className={button} disabled={busy}>{busy ? 'Submitting…' : 'Send to review queue'}</button>
            {failure && <p role="alert" className="text-red-300">{failure}</p>}
            {receipt && <p role="status" className="break-words text-emerald-300">Received, pending review. Reference: {receipt}</p>}
          </form>
        </Panel>
      </div>
      <Panel title="Historical corridor checks · not live warnings">
        <p className="mb-3 text-sm text-inkdim">These named locations were reported in an October 2021 expert committee review. Repairs or road layouts may have changed. They are not plotted as precise points because the report did not establish current geometry or rectification status.</p>
        <ul className="grid gap-3 text-sm md:grid-cols-3">
          <li className="rounded-lg border border-edge p-3"><strong>NH-16 · Khordha / Bhubaneswar</strong><p className="mt-1 text-inkdim">Hanspal, Palasuni, Baramunda, Khandagiri and Tamando. Expect merging traffic near junctions; leave room and avoid last-minute lane changes.</p></li>
          <li className="rounded-lg border border-edge p-3"><strong>NH-316 · Puri corridor</strong><p className="mt-1 text-inkdim">Malatipatpur, Dandamukundapur and Mangalpur. Reduce speed approaching junctions and watch for pedestrians and turning traffic.</p></li>
          <li className="rounded-lg border border-edge p-3"><strong>NH-53 · Kendrapara</strong><p className="mt-1 text-inkdim">Duhuria and Badapalagada. Leave a clear stopping distance and avoid overtaking near junctions or where visibility is limited.</p></li>
        </ul>
        <a className="mt-3 inline-block text-sm text-cyan-300" href="https://www.newindianexpress.com/states/odisha/2021/oct/23/experts-call-forrectification-of-black-spots-on-odisha-highways-2374776.html">Source: committee recommendations reported by The New Indian Express, 23 October 2021</a>
      </Panel>
      <Panel title="Official black-spot sources and driver precautions">
        <p className="mb-3 text-sm text-inkdim">Official black spots are separate from the community advisories above. Consult the official district/year records before travel; this map does not import an authoritative point inventory.</p>
        <div className="mb-4 flex flex-wrap gap-3 text-sm text-cyan-300"><a href="https://odishatransport.gov.in/blackSpots/Black-Spots/1">Odisha STA · district and year lookup</a><a href="https://www.blackspot.morth.gov.in/auth/users/login.cshtml">MoRTH · national black-spot portal</a></div>
        <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{Object.entries(precautions).map(([k, [label, advice]]) => <li key={k} className="rounded-lg border border-edge p-3 text-sm"><strong>{label}</strong><p className="mt-1 text-inkdim">{advice}</p></li>)}</ul>
        <p className="mt-3 text-sm text-inkdim">Always wear seat belts or an approved helmet, obey posted limits and temporary signs, and do not overtake where visibility is restricted.</p>
      </Panel>
    </div>
  </main>;
}
