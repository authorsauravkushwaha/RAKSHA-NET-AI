import { useMemo, useState } from 'react';
import { useApi } from '../../lib/hooks';
import { ErrorBanner, Loading, PageHeader, Panel, SimulatedTag, Badge } from '../../components/ui';
import RakshaMap, { type MapLayers } from '../../components/RakshaMap';
import type { Ambulance, CrashIncident, Hospital, Hotspot, RoadSegment, RiskAssessment } from '../../lib/types';

export default function RiskMap() {
  const { data: roadsData, error, loading, refresh } = useApi<{ roads: RoadSegment[] }>('/roads');
  const { data: riskData } = useApi<{ segments: { segment: RoadSegment; latest_assessment: RiskAssessment | null }[] }>('/risk/segments', 10000);
  const { data: hotspotData } = useApi<{ hotspots: Hotspot[] }>('/near-misses/heatmap', 10000);
  const { data: incidentData } = useApi<{ incidents: CrashIncident[] }>('/incidents?limit=50', 10000);
  const { data: ambData } = useApi<{ ambulances: Ambulance[] }>('/ambulances', 10000);
  const { data: hospData } = useApi<{ hospitals: Hospital[] }>('/hospitals');
  const [layers, setLayers] = useState<MapLayers>({ roads: true, hotspots: true, incidents: true, ambulances: true, hospitals: true });
  const [search, setSearch] = useState('');

  const roads = roadsData?.roads ?? [];
  const riskById = useMemo(() => Object.fromEntries((riskData?.segments ?? []).map((s) => [s.segment.id, s.latest_assessment])), [riskData]);
  const filtered = useMemo(() => roads.filter((r) => (r.name + r.code + r.highway).toLowerCase().includes(search.toLowerCase())), [roads, search]);
  const toggles: { key: keyof MapLayers; label: string }[] = [
    { key: 'roads', label: 'Road risk' }, { key: 'hotspots', label: 'Hotspots' }, { key: 'incidents', label: 'Incidents' },
    { key: 'ambulances', label: 'Ambulances' }, { key: 'hospitals', label: 'Hospitals' },
  ];

  return (
    <div>
      <PageHeader title="Road Risk Map"
        description="Geointelligence layer — monitored segments coloured by latest RiskCast score, near-miss hotspots, active incidents and simulated response resources. Map © OpenStreetMap contributors."
        right={<SimulatedTag note="demo geography" />} />
      <ErrorBanner error={error} onRetry={refresh} />
      {loading && !roadsData ? <Loading /> : (
        <div className="grid gap-4 xl:grid-cols-4">
          <Panel className="xl:col-span-3">
            <div className="mb-3 flex flex-wrap items-center gap-2">
              <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search segment, code or highway…"
                className="w-56 rounded-md border border-edge bg-panel2 px-2.5 py-1.5 text-xs outline-none placeholder:text-inkdim focus:border-accent" aria-label="Search segments" />
              {toggles.map((t) => (
                <button key={t.key} onClick={() => setLayers((l) => ({ ...l, [t.key]: !l[t.key] }))}
                  aria-pressed={layers[t.key]}
                  className={`rounded-md border px-2.5 py-1.5 text-[10px] font-bold uppercase tracking-widest transition-colors ${layers[t.key] ? 'border-cyan-400/40 bg-cyan-400/10 text-cyan-300' : 'border-edge text-inkdim hover:text-ink'}`}>
                  {t.label}
                </button>
              ))}
            </div>
            <RakshaMap segments={filtered} segmentRisk={riskById} hotspots={hotspotData?.hotspots ?? []}
              incidents={(incidentData?.incidents ?? []).filter(i => i.state !== 'RESOLVED' && i.state !== 'FALSE_ALARM')}
              ambulances={ambData?.ambulances ?? []} hospitals={hospData?.hospitals ?? []} layers={layers} height={460} />
          </Panel>
          <Panel title="Segment risk board">
            <div className="max-h-[480px] space-y-2 overflow-y-auto">
              {(riskData?.segments ?? []).length === 0 && <p className="text-xs text-inkdim">No assessments yet. Run the simulator to populate.</p>}
              {(riskData?.segments ?? []).map(({ segment, latest_assessment }) => (
                <div key={segment.id} className="rounded-lg border border-edge bg-panel2 p-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <p className="font-mono text-[10px] font-bold">{segment.code}</p>
                    {latest_assessment
                      ? <Badge className={`border ${latest_assessment.category === 'critical' ? 'border-red-500/40 bg-red-500/15 text-red-300' : latest_assessment.category === 'high' ? 'border-orange-500/40 bg-orange-500/15 text-orange-300' : latest_assessment.category === 'moderate' ? 'border-amber-400/40 bg-amber-400/10 text-amber-300' : 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'}`}>{latest_assessment.risk_score} · {latest_assessment.category}</Badge>
                      : <Badge className="border-edge text-inkdim">no data</Badge>}
                  </div>
                  <p className="mt-1 text-[10px] leading-snug text-inkdim">{segment.name}</p>
                  {latest_assessment && <p className="mt-0.5 text-[9px] text-inkdim/80">Advisory {latest_assessment.advisory_speed_kmh} km/h (limit {segment.speed_limit_kmh}) · {latest_assessment.data_source}</p>}
                </div>
              ))}
            </div>
          </Panel>
        </div>
      )}
    </div>
  );
}
