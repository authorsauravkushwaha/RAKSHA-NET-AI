from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require_permission
from app.core.config import get_settings
from app.core.database import get_db
from app.models import (Ambulance, CrashIncident, EmergencyAssignment, Hospital,
                        HospitalCapability, IncidentEvidence, RoutingRecord)
from app.schemas import AllocationRequest, AssignRequest, RecommendRequest
from app.services import neo4j_store
from app.services import routing
from app.services import serialize
from app.services.audit import write_audit
from app.services.emergency import (AmbulanceCandidate, HospitalCandidate,
                                    HospitalScoringConfig, allocate_ambulances,
                                    rank_ambulances, score_hospitals)

router = APIRouter(prefix="/emergency", tags=["emergency"])

ACTIVE_INCIDENT_STATES = ("VERIFIED", "DISPATCH_PENDING", "ACKNOWLEDGED", "RESPONDING")


def scoring_config() -> HospitalScoringConfig:
    s = get_settings()
    weights = dict(HospitalScoringConfig().weights)
    if s.hospital_scoring_weights:
        try:
            weights.update({k: float(v) for k, v in json.loads(s.hospital_scoring_weights).items()})
        except (json.JSONDecodeError, ValueError):
            pass
    total = sum(weights.values()) or 1.0
    weights = {k: round(v / total, 4) for k, v in weights.items()}   # normalise, never silently >1
    return HospitalScoringConfig(weights=weights,
                                 reference_eta_minutes=s.hospital_reference_eta_minutes,
                                 max_eta_minutes=120.0,
                                 capability_freshness_days=s.hospital_capability_freshness_days,
                                 country=s.country_profile)


def _hospital_candidates(db: Session) -> list[HospitalCandidate]:
    out = []
    for h in db.query(Hospital).all():
        caps = db.query(HospitalCapability).filter_by(hospital_id=h.id, available=True).all()
        verified = [c.verified_at for c in caps if c.verified_at is not None]
        out.append(HospitalCandidate(
            id=h.id, name=h.name, lat=h.lat, lng=h.lng,
            ed_available=h.ed_available,
            trauma_capability=h.trauma_capability,
            capabilities=[c.capability for c in caps],
            ed_beds_available=getattr(h, "ed_beds_available", None),
            ed_capacity=getattr(h, "ed_capacity", None),
            diversion=bool(getattr(h, "diversion", False)),
            availability_updated_at=h.last_availability_update,
            capabilities_updated_at=max(verified) if verified else None,
            is_simulated=h.is_simulated,
            data_source=getattr(h, "availability_source", "demo_seed") or "demo_seed"))
    return out


def _ambulance_candidates(db: Session) -> list[AmbulanceCandidate]:
    out = []
    for a in db.query(Ambulance).all():
        try:
            caps = json.loads(a.capabilities or "[]")
        except json.JSONDecodeError:
            caps = []
        out.append(AmbulanceCandidate(
            id=a.id, code=a.code, lat=a.lat, lng=a.lng, availability=a.availability,
            capabilities=caps, vehicle_type=a.vehicle_type,
            response_status=a.response_status,
            last_location_update=a.last_location_update,
            is_simulated=a.is_simulated))
    return out


def _route_fn(body: RecommendRequest):
    closures = [routing.Closure(lat=c.lat, lng=c.lng, radius_m=c.radius_m, reason=c.reason)
                for c in body.closures]

    def route(o_lat, o_lng, d_lat, d_lng):
        return routing.compute_route(o_lat, o_lng, d_lat, d_lng,
                                     road_class=body.road_class,
                                     congestion=body.congestion,
                                     closures=closures,
                                     alternates=body.alternates)
    return route


def _record_route(db, o_lat, o_lng, d_lat, d_lng, route):
    db.add(RoutingRecord(origin_lat=o_lat, origin_lng=o_lng, dest_lat=d_lat, dest_lng=d_lng,
                         provider=route["provider"], live=route["live"],
                         distance_km=route["distance_km"], duration_min=route["duration_min"]))


@router.post("/recommend")
def recommend(body: RecommendRequest, request: Request, db: Session = Depends(get_db),
              user=Depends(require_permission("emergency:read"))):
    incident = db.query(CrashIncident).filter_by(id=body.incident_id).first()
    if not incident:
        raise HTTPException(404, "Incident not found")
    if incident.state not in ACTIVE_INCIDENT_STATES:
        raise HTTPException(409, f"Incident is {incident.state}; recommendation requires a VERIFIED incident. "
                                 "Verify via /incidents/{id}/verify (operator confirmation or ≥2 independent signals).")

    route_fn = _route_fn(body)
    cfg = scoring_config()
    amb_ranked = rank_ambulances(_ambulance_candidates(db), incident.lat, incident.lng,
                                 route_fn, required_capabilities=body.ambulance_capabilities)
    best = amb_ranked[0] if amb_ranked else None
    if best:
        _record_route(db, best.ambulance.lat, best.ambulance.lng, incident.lat, incident.lng, best.route)

    scores = score_hospitals(_hospital_candidates(db), route_fn, incident.lat, incident.lng,
                             required_capabilities=body.required_capabilities,
                             max_eta_minutes=body.max_eta_minutes, config=cfg)
    hospitals_by_id = {h.id: h for h in db.query(Hospital).all()}
    for s in scores:
        h = hospitals_by_id.get(s.hospital_id)
        if h is not None:
            _record_route(db, incident.lat, incident.lng, h.lat, h.lng,
                          {"provider": s.routing_provider, "live": s.route_live,
                           "distance_km": s.distance_km, "duration_min": s.eta_minutes})
    top = next((s for s in scores if s.suitable), None)
    assignment = EmergencyAssignment(
        incident_id=incident.id,
        ambulance_id=best.ambulance.id if best else None,
        recommended_hospital_id=top.hospital_id if top else None,
        route=json.dumps({"ambulance": best.route if best else None,
                          "hospital_scores": [vars(s) for s in scores],
                          "scoring": {"weights_version": cfg.weights_version,
                                      "weights": cfg.weights,
                                      "validated": cfg.validated()}},
                         default=str),
        eta_minutes=best.route["duration_min"] if best else None,
        distance_km=best.route["distance_km"] if best else None,
        routing_provider=top.routing_provider if top else (best.route["provider"] if best else "none"),
        route_live=bool(top.route_live) if top else (bool(best.route["live"]) if best else False),
        status="recommended", recommended_by="system")
    db.add(assignment)
    if incident.state == "VERIFIED":
        incident.state = "DISPATCH_PENDING"
    write_audit(db, user.id, "emergency.recommend", "crash_incident", incident.id,
                {"assignment_id": assignment.id,
                 "hospital_weights_version": cfg.weights_version,
                 "closures": [c.model_dump() for c in body.closures]}, client_ip(request))
    db.commit()
    db.refresh(assignment)
    return {
        "assignment": serialize.assignment(assignment),
        "ambulance": serialize.ambulance(best.ambulance) if best else None,
        "ambulance_route": best.route if best else None,
        "ambulance_ranking": [{"code": m.ambulance.code, "score": m.score,
                               "eta_minutes": m.route["duration_min"],
                               "capability_match": m.capability_match,
                               "stale_position": m.stale_position,
                               "reasons": m.reasons} for m in amb_ranked[:5]],
        "hospital_scores": [vars(s) for s in scores],
        "scoring_config": {"weights": cfg.weights, "weights_version": cfg.weights_version,
                           "validated": cfg.validated(),
                           "reference_eta_minutes": cfg.reference_eta_minutes,
                           "capability_freshness_days": cfg.capability_freshness_days,
                           "country": cfg.country},
        "closures_considered": len(body.closures),
        "disclaimer": ("Decision support only. Routes labelled 'fallback-haversine' are simulated "
                       "estimates, not turn-by-turn. Hospital weights are configured defaults and are "
                       "NOT clinically validated. No emergency call is placed; a human dispatcher must "
                       "acknowledge the assignment."),
    }


@router.post("/allocate")
def allocate(body: AllocationRequest, db: Session = Depends(get_db),
             user=Depends(require_permission("emergency:read"))):
    """Multi-casualty / multi-incident allocation preview (greedy, auditable)."""
    if not body.incidents:
        raise HTTPException(422, "Provide at least one incident")
    for inc in body.incidents:
        if "incident_id" not in inc or "lat" not in inc or "lng" not in inc:
            raise HTTPException(422, "Each incident needs incident_id, lat and lng")
    default_route = routing.compute_route
    allocations = allocate_ambulances(_ambulance_candidates(db), body.incidents,
                                      default_route, required_capabilities=body.required_capabilities)
    units = [u for a in allocations for u in a["units"]]
    seen = set()
    unique_units = [u for u in units if not (u["ambulance_id"] in seen or seen.add(u["ambulance_id"]))]
    return {"allocations": allocations, "units_used": len(unique_units),
            "shortfall_total": sum(a["shortfall"] for a in allocations),
            "note": ("Greedy allocation by incident priority then capability/ETA. Not an optimiser; "
                     "a dispatcher must confirm every unit.")}


@router.post("/assign")
def assign(body: AssignRequest, request: Request, db: Session = Depends(get_db),
           user=Depends(require_permission("emergency:assign"))):
    incident = db.query(CrashIncident).filter_by(id=body.incident_id).first()
    if not incident:
        raise HTTPException(404, "Incident not found")
    if incident.state not in ACTIVE_INCIDENT_STATES:
        raise HTTPException(409, f"Incident is {incident.state}; assignment requires a VERIFIED incident "
                                 "(operator confirmation or >=2 independent signals).")
    ambulance = db.query(Ambulance).filter_by(id=body.ambulance_id).first()
    if not ambulance:
        raise HTTPException(404, "Ambulance not found")
    if ambulance.availability != "available":
        raise HTTPException(409, f"Ambulance {ambulance.code} is {ambulance.availability} — pick an available unit")

    hospital = None
    if body.hospital_id:
        hospital = db.query(Hospital).filter_by(id=body.hospital_id).first()
        if not hospital:
            raise HTTPException(404, "Hospital not found")
    else:
        latest = (db.query(EmergencyAssignment).filter_by(incident_id=incident.id)
                  .order_by(EmergencyAssignment.created_at.desc()).first())
        if latest and latest.recommended_hospital_id:
            hospital = db.query(Hospital).filter_by(id=latest.recommended_hospital_id).first()

    route = routing.compute_route(ambulance.lat, ambulance.lng, incident.lat, incident.lng)
    _record_route(db, ambulance.lat, ambulance.lng, incident.lat, incident.lng, route)

    assignment = EmergencyAssignment(
        incident_id=incident.id, ambulance_id=ambulance.id,
        recommended_hospital_id=hospital.id if hospital else None,
        assigned_hospital_id=hospital.id if hospital else None,
        route=json.dumps({"ambulance_to_scene": route, "dispatcher_note": body.note,
                          "override": bool(body.hospital_id)}),
        eta_minutes=route["duration_min"], distance_km=route["distance_km"],
        routing_provider=route["provider"], route_live=route["live"],
        status="assigned", recommended_by="system", assigned_by=user.id,
        acknowledged_at=datetime.now(timezone.utc))
    db.add(assignment)

    ambulance.availability = "assigned"
    ambulance.assigned_incident_id = incident.id
    ambulance.response_status = "dispatched"
    if incident.state in ("VERIFIED", "DISPATCH_PENDING"):
        incident.state = "ACKNOWLEDGED"
        incident.acknowledged_at = datetime.now(timezone.utc)
    write_audit(db, user.id, "emergency.assign", "crash_incident", incident.id,
                {"ambulance_id": ambulance.id, "hospital_id": hospital.id if hospital else None,
                 "override": bool(body.hospital_id), "note": body.note}, client_ip(request))
    db.commit()
    neo4j_store.sync_dispatch(incident.id, ambulance.code, hospital.name if hospital else "unknown",
                              None, route["duration_min"])
    neo4j_store.sync_incident(getattr(incident, "road_segment_id", None) or "unassigned",
                              incident.id, incident.state, float(incident.detection_confidence or 0))
    db.refresh(assignment)
    return {"assignment": serialize.assignment(assignment),
            "ambulance": serialize.ambulance(ambulance),
            "hospital": serialize.hospital(hospital) if hospital else None,
            "route": route,
            "note": "Simulated dispatch. No real emergency service was contacted."}


@router.get("/{incident_id}/tracking")
def tracking(incident_id: str, db: Session = Depends(get_db),
             user=Depends(require_permission("emergency:read"))):
    incident = db.query(CrashIncident).filter_by(id=incident_id).first()
    if not incident:
        raise HTTPException(404, "Incident not found")
    assignments = (db.query(EmergencyAssignment).filter_by(incident_id=incident_id)
                   .order_by(EmergencyAssignment.created_at.asc()).all())
    timeline = [{"ts": serialize.ts(i.created_at), "event": f"Incident created ({i.source}) — state {i.state}"} for i in [incident]]
    if incident.acknowledged_at:
        timeline.append({"ts": serialize.ts(incident.acknowledged_at), "event": "Acknowledged by dispatcher"})
    for a in assignments:
        timeline.append({"ts": serialize.ts(a.created_at), "event": f"Assignment ({a.status}) — provider {a.routing_provider}, ETA {a.eta_minutes}"})
    if incident.resolved_at:
        timeline.append({"ts": serialize.ts(incident.resolved_at), "event": "Incident resolved"})
    evidence = db.query(IncidentEvidence).filter_by(incident_id=incident_id).all()
    return {"incident": serialize.incident(incident),
            "assignments": [serialize.assignment(a) for a in assignments],
            "timeline": timeline,
            "evidence_count": len(evidence)}


@router.post("/{incident_id}/close")
def close_case(incident_id: str, request: Request, db: Session = Depends(get_db),
               user=Depends(require_permission("emergency:assign"))):
    incident = db.query(CrashIncident).filter_by(id=incident_id).first()
    if not incident:
        raise HTTPException(404, "Incident not found")
    try:
        from app.services.crash_detection import InvalidTransition, transition
        transition(incident.state, "RESOLVED")
    except Exception:
        raise HTTPException(409, f"Cannot resolve incident in state {incident.state}")
    incident.state = "RESOLVED"
    incident.resolved_at = datetime.now(timezone.utc)
    for a in db.query(EmergencyAssignment).filter_by(incident_id=incident_id, status="assigned"):
        a.status = "completed"
        a.resolved_at = datetime.now(timezone.utc)
        amb = db.query(Ambulance).filter_by(id=a.ambulance_id).first()
        if amb:
            amb.availability = "available"
            amb.response_status = "idle"
            amb.assigned_incident_id = None
    write_audit(db, user.id, "emergency.close", "crash_incident", incident.id, {}, client_ip(request))
    db.commit()
    return {"incident": serialize.incident(incident), "message": "Case closed; resources released."}
