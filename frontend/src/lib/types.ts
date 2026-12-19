export type RoleName = 'SYSTEM_ADMIN' | 'AUTHORITY' | 'DISPATCHER' | 'PARAMEDIC' | 'DRIVER' | 'ANALYST';

export interface User { id: string; email: string; full_name: string; role: RoleName | null; phone: string; is_active: boolean; created_at: string; last_login: string | null; }

export interface RoadSegment {
  id: string; code: string; name: string; highway: string; country: string; road_class: string;
  direction: string; start_lat: number; start_lng: number; end_lat: number; end_lng: number;
  length_km: number; curvature: 'none' | 'gentle' | 'moderate' | 'sharp'; gradient_percent: number;
  lanes: number; speed_limit_kmh: number; lit: boolean; accident_prone: boolean; is_demo: boolean;
}

export interface RiskFactor { code: string; label: string; points: number; }
export interface RiskAssessment {
  id: string; road_segment_id: string | null; risk_score: number; category: 'low' | 'moderate' | 'high' | 'critical';
  factors: RiskFactor[]; advisory_speed_kmh: number; confidence: number; data_source: string; created_at: string;
}

export interface NearMissEvent {
  id: string; road_segment_id: string | null; event_type: string; lat: number; lng: number;
  vehicle_a: string | null; vehicle_b: string | null; relative_speed_kmh: number | null;
  ttc_seconds: number | null; pet_seconds: number | null; severity: 'low' | 'moderate' | 'high' | 'severe';
  confidence: number; sensor_source: string; verification_status: string; created_at: string;
}

export interface Hotspot {
  id: string; road_segment_id: string | null; lat: number; lng: number;
  near_miss_count: number; severity_weight: number; dominant_event_type: string;
  last_event_at: string | null; recommendation: string;
}

export type IncidentState = 'NORMAL' | 'SUSPECTED' | 'CORROBORATING' | 'VERIFIED' | 'DISPATCH_PENDING' | 'ACKNOWLEDGED' | 'RESPONDING' | 'RESOLVED' | 'FALSE_ALARM';

export interface IncidentEvidence { id: string; signal_type: string; payload: Record<string, unknown>; confidence: number; source: string; created_at: string; }
export interface CrashIncident {
  id: string; road_segment_id: string | null; lat: number; lng: number; state: IncidentState;
  severity: string; vehicles_involved: number | null; possible_blockage: boolean | null;
  detection_confidence: number; source: string; description: string; rejected_reason: string;
  created_at: string; updated_at: string; acknowledged_at: string | null; resolved_at: string | null;
  evidence: IncidentEvidence[];
}

export interface Ambulance {
  id: string; code: string; vehicle_type: string; lat: number; lng: number;
  availability: 'available' | 'assigned' | 'offline'; capabilities: string[];
  is_simulated: boolean; last_location_update: string | null; assigned_incident_id: string | null; response_status: string;
}

export interface Hospital {
  id: string; name: string; lat: number; lng: number; address: string; ed_available: boolean;
  trauma_capability: 'I' | 'II' | 'III' | 'none'; contact: string; is_simulated: boolean;
  last_availability_update: string | null; capabilities: string[];
}

export interface HospitalScore {
  hospital_id: string; name: string; suitable: boolean; suitability: number;
  eta_minutes: number; distance_km: number; routing_provider: string; route_live: boolean;
  reasons: string[]; rejections: string[];
}

export interface EmergencyAssignment {
  id: string; incident_id: string; ambulance_id: string | null;
  recommended_hospital_id: string | null; assigned_hospital_id: string | null;
  route: Record<string, unknown>; eta_minutes: number | null; distance_km: number | null;
  routing_provider: string; route_live: boolean; status: string;
  recommended_by: string; assigned_by: string | null; created_at: string;
}

export interface SensorT {
  id: string; code: string; name: string; sensor_type: string; road_segment_id: string | null;
  lat: number; lng: number; status: 'online' | 'degraded' | 'offline';
  firmware: string;            // SDK/agent build version for onboard (vehicle) units
  is_simulated: boolean; last_heartbeat: string | null;
}

export interface Alert {
  id: string; level: 'info' | 'caution' | 'danger' | 'critical'; title: string; message: string;
  audience: string; road_segment_id: string | null; incident_id: string | null;
  acknowledged: boolean; created_at: string;
}

export interface SimulationStatus {
  running: boolean; scenario: string | null; speed: number; started_at: string | null;
  queued_messages: number; gateway_online: boolean; tick: number;
  log: { ts: string; kind: string; message: string; data: Record<string, unknown> }[];
  scenarios: { id: string; title: string; description: string }[];
  mode: string;
}
