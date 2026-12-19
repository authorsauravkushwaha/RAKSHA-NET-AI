"""SQLAlchemy → JSON-safe dict serializers (UTC ISO timestamps)."""
from __future__ import annotations

from datetime import datetime, timezone

def ts(v: datetime | None) -> str | None:
    if v is None:
        return None
    if v.tzinfo is None:
        v = v.replace(tzinfo=timezone.utc)
    return v.astimezone(timezone.utc).isoformat()

def jload(raw, default):
    import json
    if raw is None:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default

def road_segment(r) -> dict:
    return {"id": r.id, "code": r.code, "name": r.name, "highway": r.highway,
            "country": r.country, "road_class": r.road_class, "direction": r.direction,
            "start_lat": r.start_lat, "start_lng": r.start_lng, "end_lat": r.end_lat, "end_lng": r.end_lng,
            "length_km": r.length_km, "curvature": r.curvature, "gradient_percent": r.gradient_percent,
            "lanes": r.lanes, "speed_limit_kmh": r.speed_limit_kmh, "lit": r.lit,
            "accident_prone": r.accident_prone, "is_demo": r.is_demo}

def sensor(s) -> dict:
    return {"id": s.id, "code": s.code, "name": s.name, "sensor_type": s.sensor_type,
            "road_segment_id": s.road_segment_id, "lat": s.lat, "lng": s.lng,
            "status": s.status, "firmware": s.firmware, "is_simulated": s.is_simulated,
            "last_heartbeat": ts(s.last_heartbeat)}

def telemetry(t) -> dict:
    return {"id": t.id, "sensor_id": t.sensor_id, "road_segment_id": t.road_segment_id,
            "vehicle_track_id": t.vehicle_track_id, "vehicle_type": t.vehicle_type,
            "speed_kmh": t.speed_kmh, "heading_deg": t.heading_deg, "lat": t.lat, "lng": t.lng,
            "event_type": t.event_type, "raw_source": t.raw_source,
            "observed_at": ts(t.observed_at) if getattr(t, "observed_at", None) else None,
            "meta": jload(getattr(t, "meta", None), {}), "created_at": ts(t.created_at)}

def risk_assessment(r) -> dict:
    return {"id": r.id, "road_segment_id": r.road_segment_id, "risk_score": r.risk_score,
            "category": r.category, "factors": jload(r.factors, []),
            "advisory_speed_kmh": r.advisory_speed_kmh, "confidence": r.confidence,
            "data_source": r.data_source, "created_at": ts(r.created_at),
            "raw_score": getattr(r, "raw_score", None),
            "risk_probability": getattr(r, "risk_probability", None),
            "probability_calibrated": getattr(r, "probability_calibrated", False),
            "vehicle_class": getattr(r, "vehicle_class", "car")}

def near_miss(n) -> dict:
    return {"id": n.id, "road_segment_id": n.road_segment_id, "event_type": n.event_type,
            "lat": n.lat, "lng": n.lng, "vehicle_a": n.vehicle_a, "vehicle_b": n.vehicle_b,
            "relative_speed_kmh": n.relative_speed_kmh, "ttc_seconds": n.ttc_seconds,
            "pet_seconds": n.pet_seconds, "severity": n.severity, "confidence": n.confidence,
            "sensor_source": n.sensor_source, "verification_status": n.verification_status,
            "device_id": getattr(n, "device_id", None), "dedup_key": getattr(n, "dedup_key", None),
            "observed_at": ts(getattr(n, "observed_at", None)),
            "created_at": ts(n.created_at)}

def hotspot(h) -> dict:
    return {"id": h.id, "road_segment_id": h.road_segment_id, "lat": h.lat, "lng": h.lng,
            "near_miss_count": h.near_miss_count, "severity_weight": h.severity_weight,
            "dominant_event_type": h.dominant_event_type, "last_event_at": ts(h.last_event_at),
            "recommendation": h.recommendation,
            "cell_key": getattr(h, "cell_key", None),
            "window_days": getattr(h, "window_days", None),
            "window_start": ts(getattr(h, "window_start", None)),
            "event_type_counts": jload(getattr(h, "event_type_counts", None), {}),
            "exposure_passes": getattr(h, "exposure_passes", 0) or 0,
            "exposure_normalised": bool(getattr(h, "exposure_passes", 0)),
            "verified_only": True}

def evidence(e) -> dict:
    return {"id": e.id, "signal_type": e.signal_type, "payload": jload(e.payload, {}),
            "confidence": e.confidence, "source": e.source, "created_at": ts(e.created_at),
            "device_id": getattr(e, "device_id", None),
            "signature_valid": getattr(e, "signature_valid", None),
            "observed_at": ts(getattr(e, "observed_at", None))}

def incident(i) -> dict:
    return {"id": i.id, "road_segment_id": i.road_segment_id, "lat": i.lat, "lng": i.lng,
            "state": i.state, "severity": i.severity, "vehicles_involved": i.vehicles_involved,
            "estimated_victims": getattr(i, "estimated_victims", None),
            "severity_basis": jload(getattr(i, "severity_basis", None), {}),
            "possible_blockage": i.possible_blockage, "detection_confidence": i.detection_confidence,
            "source": i.source, "description": i.description, "rejected_reason": i.rejected_reason,
            "created_at": ts(i.created_at), "updated_at": ts(i.updated_at),
            "acknowledged_at": ts(i.acknowledged_at), "resolved_at": ts(i.resolved_at),
            "evidence": [evidence(e) for e in getattr(i, "evidence", [])]}

def ambulance(a) -> dict:
    return {"id": a.id, "code": a.code, "vehicle_type": a.vehicle_type, "lat": a.lat, "lng": a.lng,
            "availability": a.availability, "capabilities": jload(a.capabilities, []),
            "is_simulated": a.is_simulated, "last_location_update": ts(a.last_location_update),
            "assigned_incident_id": getattr(a, "assigned_incident_id", None),
            "response_status": getattr(a, "response_status", "idle")}

def hospital(h) -> dict:
    return {"id": h.id, "name": h.name, "lat": h.lat, "lng": h.lng, "address": h.address,
            "ed_available": h.ed_available, "trauma_capability": h.trauma_capability,
            "contact": h.contact, "is_simulated": h.is_simulated,
            "last_availability_update": ts(h.last_availability_update),
            "ed_beds_available": getattr(h, "ed_beds_available", None),
            "ed_capacity": getattr(h, "ed_capacity", None),
            "diversion": getattr(h, "diversion", False),
            "availability_source": getattr(h, "availability_source", "demo_seed"),
            "capabilities": [c.capability for c in getattr(h, "capabilities", []) if c.available]}

def assignment(a) -> dict:
    return {"id": a.id, "incident_id": a.incident_id, "ambulance_id": a.ambulance_id,
            "recommended_hospital_id": a.recommended_hospital_id,
            "assigned_hospital_id": a.assigned_hospital_id,
            "route": jload(a.route, {}), "eta_minutes": a.eta_minutes,
            "distance_km": a.distance_km, "routing_provider": a.routing_provider,
            "route_live": a.route_live, "status": a.status,
            "recommended_by": a.recommended_by, "assigned_by": a.assigned_by,
            "created_at": ts(a.created_at), "acknowledged_at": ts(a.acknowledged_at),
            "resolved_at": ts(a.resolved_at)}

def alert(a) -> dict:
    return {"id": a.id, "level": a.level, "title": a.title, "message": a.message,
            "audience": a.audience, "road_segment_id": a.road_segment_id,
            "incident_id": a.incident_id, "acknowledged": a.acknowledged, "created_at": ts(a.created_at)}

def audit_log(a) -> dict:
    return {"id": a.id, "user_id": a.user_id, "action": a.action, "entity": a.entity,
            "entity_id": a.entity_id, "details": jload(a.details, {}),
            "ip_address": a.ip_address, "created_at": ts(a.created_at)}

def user(u) -> dict:
    return {"id": u.id, "email": u.email, "full_name": u.full_name,
            "role": u.role.name if u.role else None, "phone": u.phone,
            "is_active": u.is_active, "created_at": ts(u.created_at), "last_login": ts(u.last_login)}

def notification(n) -> dict:
    return {"id": n.id, "alert_id": n.alert_id, "channel": n.channel,
            "recipient": n.recipient, "status": n.status, "created_at": ts(n.created_at)}

def health(s) -> dict:
    return {"id": s.id, "component": s.component, "status": s.status,
            "details": jload(s.details, {}), "checked_at": ts(s.checked_at)}
