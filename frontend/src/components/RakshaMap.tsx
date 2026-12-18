import { useEffect, useMemo, useRef } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import type { Ambulance, CrashIncident, Hospital, Hotspot, RoadSegment, RiskAssessment } from '../lib/types';
import { riskDot } from '../lib/format';

export interface MapLayers {
  roads: boolean; hotspots: boolean; incidents: boolean; ambulances: boolean; hospitals: boolean;
}

interface Props {
  segments: RoadSegment[];
  segmentRisk?: Record<string, RiskAssessment | null>;
  hotspots?: Hotspot[];
  incidents?: CrashIncident[];
  ambulances?: Ambulance[];
  hospitals?: Hospital[];
  layers: MapLayers;
  height?: number;
}

const DEMO_CENTER: [number, number] = [22.34, 87.35];

export default function RakshaMap({ segments, segmentRisk, hotspots = [], incidents = [], ambulances = [], hospitals = [], layers, height = 420 }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerRef = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, { center: DEMO_CENTER, zoom: 11, zoomControl: true });
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 18,
      attribution: '&copy; OpenStreetMap contributors (demo data — facilities shown are simulated)',
    }).addTo(map);
    layerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;
    return () => { map.remove(); mapRef.current = null; };
  }, []);

  const overlayKey = useMemo(
    () => JSON.stringify({ layers, segments: segments.map(s => s.id), hotspots: hotspots.map(h => [h.id, h.near_miss_count]),
      incidents: incidents.map(i => [i.id, i.state]), ambulances: ambulances.map(a => [a.id, a.lat, a.lng]),
      hospitals: hospitals.map(h => h.id), segmentRisk }),
    [layers, segments, hotspots, incidents, ambulances, hospitals, segmentRisk],
  );

  useEffect(() => {
    const map = mapRef.current;
    const group = layerRef.current;
    if (!map || !group) return;
    group.clearLayers();

    if (layers.roads) {
      for (const seg of segments) {
        const risk = segmentRisk?.[seg.id];
        const color = riskDot(risk?.category);
        L.polyline([[seg.start_lat, seg.start_lng], [seg.end_lat, seg.end_lng]], {
          color, weight: 7, opacity: 0.85,
        }).bindPopup(
          `<strong>${seg.name}</strong><br/>Limit ${seg.speed_limit_kmh} km/h · curvature ${seg.curvature}<br/>` +
          (risk ? `Risk ${risk.risk_score}/100 (${risk.category}) — advisory ${risk.advisory_speed_kmh} km/h` : 'No assessment yet') +
          (seg.is_demo ? '<br/><em>Demo segment</em>' : ''),
        ).addTo(group);
      }
    }
    if (layers.hotspots) {
      for (const h of hotspots) {
        L.circleMarker([h.lat, h.lng], {
          radius: Math.min(26, 8 + h.near_miss_count * 3),
          color: '#f59e0b', fillColor: '#f59e0b', fillOpacity: 0.35, weight: 2,
        }).bindPopup(
          `<strong>Near-miss hotspot</strong><br/>${h.near_miss_count} events · severity weight ${h.severity_weight.toFixed(1)}<br/>` +
          `Dominant: ${h.dominant_event_type}<br/><em>${h.recommendation}</em>`,
        ).addTo(group);
      }
    }
    if (layers.incidents) {
      for (const i of incidents) {
        const color = i.state === 'RESOLVED' ? '#34d399' : i.state === 'FALSE_ALARM' ? '#94a3b8' : '#ef4444';
        L.circleMarker([i.lat, i.lng], { radius: 10, color, fillColor: color, fillOpacity: 0.7, weight: 2 })
          .bindPopup(`<strong>Crash incident — ${i.state}</strong><br/>${i.description.slice(0, 140)}<br/>Confidence ${(i.detection_confidence * 100).toFixed(0)}% · source ${i.source}`)
          .addTo(group);
      }
    }
    if (layers.ambulances) {
      for (const a of ambulances) {
        L.marker([a.lat, a.lng], {
          icon: L.divIcon({ className: '', html: `<div style="background:#0f1729;border:2px solid ${a.availability === 'available' ? '#22c55e' : '#f59e0b'};color:#dbe4f5;border-radius:6px;padding:2px 5px;font:700 10px ui-monospace,monospace;white-space:nowrap">🚑 ${a.code}</div>`, iconSize: [0, 0] }),
        }).bindPopup(`<strong>${a.code}</strong> (${a.vehicle_type})<br/>Status: ${a.availability} · ${a.response_status}${a.is_simulated ? '<br/><em>Simulated unit</em>' : ''}`).addTo(group);
      }
    }
    if (layers.hospitals) {
      for (const h of hospitals) {
        L.marker([h.lat, h.lng], {
          icon: L.divIcon({ className: '', html: `<div style="background:#0f1729;border:2px solid ${h.trauma_capability === 'I' ? '#22d3ee' : '#3b82f6'};color:#dbe4f5;border-radius:6px;padding:2px 5px;font:700 10px ui-monospace,monospace;white-space:nowrap">🏥 T${h.trauma_capability}</div>`, iconSize: [0, 0] }),
        }).bindPopup(`<strong>${h.name}</strong><br/>Trauma level ${h.trauma_capability} · ED ${h.ed_available ? 'available' : 'NOT available'}${h.is_simulated ? '<br/><em>Simulated facility — not a real hospital</em>' : ''}`).addTo(group);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [overlayKey]);

  return (
    <div className="relative">
      <div ref={containerRef} style={{ height }} className="w-full overflow-hidden rounded-lg border border-edge" />
      <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[10px] text-inkdim">
        <span className="flex items-center gap-1.5"><i className="h-2 w-4 rounded-sm bg-emerald-400 inline-block" /> low risk road</span>
        <span className="flex items-center gap-1.5"><i className="h-2 w-4 rounded-sm bg-amber-400 inline-block" /> moderate</span>
        <span className="flex items-center gap-1.5"><i className="h-2 w-4 rounded-sm bg-orange-400 inline-block" /> high</span>
        <span className="flex items-center gap-1.5"><i className="h-2 w-4 rounded-sm bg-red-500 inline-block" /> critical</span>
        <span className="flex items-center gap-1.5"><i className="h-3 w-3 rounded-full bg-amber-400/50 border border-amber-400 inline-block" /> near-miss hotspot</span>
        <span className="flex items-center gap-1.5">🚑 ambulance (simulated)</span>
        <span className="flex items-center gap-1.5">🏥 hospital (simulated)</span>
      </div>
    </div>
  );
}
