from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require_permission
from app.core.database import get_db
from app.models import (Ambulance, CrashIncident, EmergencyAssignment, Hospital,
                        HospitalCapability, IncidentEvidence, RoutingRecord)
from app.schemas import AssignRequest, RecommendRequest
from app.services import neo4j_store
from app.services import serialize
from app.services import routing
from app.services.audit import write_audit
from app.services.emergency import HospitalCandidate, score_hospitals, select_ambulance

router = APIRouter(prefix="/emergency", tags=["emergency"])


def _hospital_candidates(db: Session) -> list[HospitalCandidate]:
    out = []
    for h in db.query(Hospital).all():
        caps = [c.capability for c in db.query(HospitalCapability).filter_by(hospital_id=h.id, available=True)]
        out.append(HospitalCandidate(id=h.id, name=h.name, lat=h.lat, lng=h.lng,
                                     ed_available=h.ed_available,
                                     trauma_capability=h.trauma_capability,
                                     capabilities=caps))
    return out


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
    if incident.state not in ("VERIFIED", "DISPATCH_PENDING", "ACKNOWLEDGED", "RESPONDING"):
        raise HTTPException(409, f"Incident is {incident.state}; recommendation requires a VERIFIED incident. "
                                 "Verify via /incidents/{id}/verify (operator confirmation or ≥2 independent signals).")

    ambulances = db.query(Ambulance).filter(Ambulance.availability == "available").all()
    best = select_ambulance(ambulances, incident.lat, incident.lng, routing.compute_route)
    if best:
        _record_route(db, best[0].lat, best[0].lng, incident.lat, incident.lng, best[1])

    scores = score_hospitals(_hospital_candidates(db), routing.compute_route,
                             incident.lat, incident.lng,
                             required_capabilities=body.required_capabilities,
                             max_eta_minutes=body.max_eta_minutes)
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
        ambulance_id=best[0].id if best else None,
        recommended_hospital_id=top.hospital_id if top else None,
        route=json.dumps({"ambulance": best[1] if best else None,
                          "hospital_scores": [vars(s) for s in scores]}, default=str),
        eta_minutes=best[1]["duration_min"] if best else None,
        distance_km=best[1]["distance_km"] if best else None,
        routing_provider=top.routing_provider if top else (best[1]["provider"] if best else "none"),
        route_live=bool(top.route_live) if top else (bool(best[1]["live"]) if best else False),
        status="recommended", recommended_by="system")
    db.add(assignment)
    if incident.state == "VERIFIED":
        incident.state = "DISPATCH_PENDING"
    write_audit(db, user.id, "emergency.recommend", "crash_incident", incident.id,
                {"assignment_id": assignment.id}, client_ip(request))
    db.commit()
    db.refresh(assignment)
    return {
        "assignment": serialize.assignment(assignment),
        "ambulance": serialize.ambulance(best[0]) if best else None,
        "ambulance_route": best[1] if best else None,
        "hospital_scores": [vars(s) for s in scores],
        "disclaimer": "Decision support only. Routes labelled 'fallback-haversine' are simulated estimates, not turn-by-turn. "
                      "No emergency call is placed; a human dispatcher must acknowledge the assignment.",
    }


@router.post("/assign")
def assign(body: AssignRequest, request: Request, db: Session = Depends(get_db),
           user=Depends(require_permission("emergency:assign"))):
    incident = db.query(CrashIncident).filter_by(id=body.incident_id).first()
    if not incident:
        raise HTTPException(404, "Incident not found")
    if incident.state not in ("VERIFIED", "DISPATCH_PENDING", "ACKNOWLEDGED", "RESPONDING"):
        raise HTTPException(409, f"Incident is {incident.state}; assignment requires a VERIFIED incident "
                                 "(operator confirmation or >=2 independent signals).")
    ambulance = db.query(Ambulance).filter_by(id=body.ambulance_id).first()
    if not ambulance:
        raise HTTPException(404, "Ambulance not found")
    if ambulance.availability != "available":
        raise HTTPException(409, f"Ambulance {ambulance.code} is {ambulance.availability} — pick an available unit")

    # Determine hospital: explicit dispatcher choice (override) or latest recommendation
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
        from app.services.crash_detection import transition, InvalidTransition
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
