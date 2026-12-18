import { useApi } from '../../lib/hooks';
import { Badge, ErrorBanner, Loading, PageHeader, Panel } from '../../components/ui';
import { getGeminiKey, getGroqKey, setAiKey } from '../../lib/ai';

interface ProfileResponse {
  country_profile: {
    code: string; name: string; units: string; emergency_number: string;
    road_classifications: string[]; default_speed_limits_kmh: Record<string, number>;
    mapping_provider: string; routing_provider: string; languages: string[]; medical_facility_categories: string[];
  };
  risk_thresholds: Record<string, number>;
  cors_origins: string[]; osrm_configured: boolean; mqtt_configured: boolean; environment: string;
  advisory_note: string;
}

export default function Settings() {
  const { data, error, loading, refresh } = useApi<ProfileResponse>('/settings/profile');
  const p = data?.country_profile;
  return (
    <div>
      <PageHeader title="Settings & Country Profile"
        description="RAKSHA-NET is country-configurable by design. Changing COUNTRY_PROFILE (or a JSON override) re-derives limits, units, emergency numbers, mapping and facility taxonomy — core logic stays jurisdiction-agnostic."
        right={<button onClick={refresh} className="rounded-md border border-edge px-2.5 py-1.5 text-[10px] font-bold uppercase tracking-widest text-inkdim hover:text-ink">↻ Refresh</button>} />
      <ErrorBanner error={error} onRetry={refresh} />
      {loading && !data ? <Loading /> : data && p && (
        <div className="grid gap-4 xl:grid-cols-2">
          <Panel title={`Country profile — ${p.name} (${p.code})`}>
            <dl className="grid grid-cols-2 gap-2 text-[10px]">
              {[['Units', p.units], ['Emergency number (display only)', p.emergency_number || 'not configured'], ['Mapping provider', p.mapping_provider], ['Routing provider', p.routing_provider], ['Languages', p.languages.join(', ')], ['Road classes', p.road_classifications.join(', ')], ['Facility categories', p.medical_facility_categories.join(', ')]].map(([k, v]) => (
                <div key={String(k)} className="rounded-md border border-edge bg-panel2 px-2.5 py-2"><dt className="text-[8px] uppercase tracking-widest text-inkdim">{k}</dt><dd className="mt-0.5 font-semibold">{v}</dd></div>
              ))}
            </dl>
            <p className="mt-3 text-[9px] font-bold uppercase tracking-widest text-inkdim">Default speed limits (demo defaults — not legal advice)</p>
            <div className="mt-1 flex flex-wrap gap-2">
              {Object.entries(p.default_speed_limits_kmh).map(([k, v]) => (
                <Badge key={k} className="border-edge text-ink">{k.replace(/_/g, ' ')}: {v} km/h</Badge>
              ))}
            </div>
          </Panel>
          <div className="space-y-4">
            <Panel title="Risk model thresholds">
              <div className="flex gap-3">
                {Object.entries(data.risk_thresholds).map(([k, v]) => (
                  <div key={k} className="flex-1 rounded-md border border-edge bg-panel2 px-2 py-2 text-center">
                    <p className="text-[8px] uppercase tracking-widest text-inkdim">{k} ≥</p>
                    <p className="text-xl font-bold tabular-nums">{v}</p>
                  </div>
                ))}
              </div>
              <p className="mt-2 text-[9px] text-inkdim">Thresholds configurable via environment (RISK_THRESHOLD_*). Weights live in <code>app/services/risk_engine.py</code> (v1.0, versioned as riskcast-baseline-1.0).</p>
            </Panel>
            <Panel title="Free APIs & AI (browser-direct)">
              <ul className="space-y-1.5 text-[10px]">
                <li className="flex items-center justify-between gap-2"><span>Open-Meteo weather (no key)</span><Badge className="border-emerald-500/40 bg-emerald-500/10 text-emerald-300">free · live</Badge></li>
                <li className="flex items-center justify-between gap-2"><span>OpenStreetMap tiles + ODbL</span><Badge className="border-emerald-500/40 bg-emerald-500/10 text-emerald-300">free</Badge></li>
                <li className="flex items-center justify-between gap-2"><span>OSRM public routing (fallback-labelled)</span><Badge className="border-emerald-500/40 bg-emerald-500/10 text-emerald-300">free</Badge></li>
                <li className="flex items-center justify-between gap-2"><span>Groq / Gemini free-tier LLM (shift brief)</span><Badge className="border-cyan-400/40 bg-cyan-400/10 text-cyan-300">optional key</Badge></li>
              </ul>
              <div className="mt-3 space-y-2">
                {([['groq', 'Groq API key', 'gsk_…'], ['gemini', 'Gemini API key', 'AIza…']] as const).map(([provider, label, ph]) => (
                  <div key={provider}>
                    <label htmlFor={`key-${provider}`} className="mb-1 block text-[8px] font-bold uppercase tracking-widest text-inkdim">{label}</label>
                    <div className="flex gap-1.5">
                      <input id={`key-${provider}`} type="password" autoComplete="off" placeholder={ph} defaultValue={provider === 'groq' ? getGroqKey() : getGeminiKey()}
                        onChange={(e) => setAiKey(provider, e.target.value)}
                        className="min-w-0 flex-1 rounded-md border border-edge bg-panel2 px-2 py-1.5 text-[10px] outline-none focus:border-accent" />
                      <button onClick={() => setAiKey(provider, '')} className="rounded-md border border-edge px-2 py-1.5 text-[9px] uppercase tracking-widest text-inkdim hover:text-red-300">Clear</button>
                    </div>
                  </div>
                ))}
                <p className="text-[8px] leading-snug text-inkdim">Keys are stored <b>only in this browser</b> (localStorage), sent only to the provider's own API, and never reach the RAKSHA-NET backend. No key? The AI brief falls back to a clearly-labelled on-device template.</p>
              </div>
            </Panel>
            <Panel title="Integrations">
              <ul className="space-y-1.5 text-[10px]">
                <li className="flex items-center justify-between"><span>OSRM routing (live routes)</span><Badge className={data.osrm_configured ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300' : 'border-amber-400/40 bg-amber-400/10 text-amber-300'}>{data.osrm_configured ? 'configured' : 'fallback (simulated)'}</Badge></li>
                <li className="flex items-center justify-between"><span>MQTT sensor broker</span><Badge className={data.mqtt_configured ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300' : 'border-slate-600 bg-slate-800/40 text-slate-400'}>{data.mqtt_configured ? 'configured' : 'stub mode'}</Badge></li>
                <li className="flex items-center justify-between"><span>Environment</span><Badge className="border-cyan-400/40 bg-cyan-400/10 text-cyan-300">{data.environment}</Badge></li>
              </ul>
              <p className="mt-3 rounded-md border border-edge bg-panel2 px-2 py-1.5 text-[9px] leading-snug text-inkdim">{data.advisory_note}</p>
              <p className="mt-2 text-[9px] text-inkdim">CORS allowlist: {data.cors_origins.join(', ')}</p>
            </Panel>
          </div>
        </div>
      )}
    </div>
  );
}
