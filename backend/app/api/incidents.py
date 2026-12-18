from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require_permission
from app.core.database import get_db
from app.models import CrashIncident, IncidentEvidence, RoadSegment
from app.schemas import EvidenceAddRequest, IncidentCreate, IncidentStatusPatch, RejectRequest, VerifyRequest
from app.services import mongo_store
from app.services import serialize
from app.services.audit import create_alert, write_audit
from app.services.crash_detection import (InvalidTransition, evaluate_verification,
                                          transition)

router = APIRouter(prefix="/incidents", tags=["incidents"])


@router.post("", status_code=201)
def create_incident(body: IncidentCreate, request: Request, db: Session = Depends(get_db),
                    user=Depends(require_permission("incidents:write"))):
    incident = CrashIncident(road_segment_id=body.road_segment_id, lat=body.lat, lng=body.lng,
                             state="SUSPECTED", severity="unknown",
                             vehicles_involved=body.vehicles_involved,
                             possible_blockage=body.possible_blockage,
                             detection_confidence=body.signal_confidence if body.signal_type else 0.4,
                             source=body.source if body.source in ("manual", "telemetry", "camera", "radar", "connected_vehicle", "simulated") else "manual",
                             description=body.description, reported_by=user.id)
    db.add(incident)
    db.flush()
    if body.signal_type:
        db.add(IncidentEvidence(incident_id=incident.id, signal_type=body.signal_type,
                                payload=json.dumps({"reported_via": "api"}),
                                confidence=body.signal_confidence,
                                source="simulated" if body.source == "simulated" else "real"))
    write_audit(db, user.id, "incidents.create", "crash_incident", incident.id,
                {"source": body.source, "description": body.description[:200]}, client_ip(request))
    create_alert(db, level="danger", title="SUSPECTED crash reported",
                 message=f"{body.description[:160]} — awaiting corroboration or operator decision.",
                 audience="all", road_segment_id=body.road_segment_id, incident_id=incident.id)
    db.commit()
    db.refresh(incident)
    return {"incident": serialize.incident(incident),
            "note": "SUSPECTED only. Requires ≥2 independent signals or operator confirmation to become VERIFIED."}


@router.get("")
def list_incidents(state: str | None = None, limit: int = 100,
                   db: Session = Depends(get_db), user=Depends(require_permission("incidents:read"))):
    q = db.query(CrashIncident)
    if state:
        q = q.filter_by(state=state.upper())
    rows = q.order_by(CrashIncident.created_at.desc()).limit(min(limit, 500)).all()
    return {"incidents": [serialize.incident(i) for i in rows], "total": len(rows)}


@router.get("/{incident_id}")
def get_incident(incident_id: str, db: Session = Depends(get_db),
                 user=Depends(require_permission("incidents:read"))):
    i = db.query(CrashIncident).filter_by(id=incident_id).first()
    if not i:
        raise HTTPException(404, "Incident not found")
    return {"incident": serialize.incident(i)}


@router.patch("/{incident_id}/status")
def patch_status(incident_id: str, body: IncidentStatusPatch, request: Request,
                 db: Session = Depends(get_db), user=Depends(require_permission("incidents:write"))):
    i = db.query(CrashIncident).filter_by(id=incident_id).first()
    if not i:
        raise HTTPException(404, "Incident not found")
    if body.state in ("VERIFIED", "FALSE_ALARM"):
        raise HTTPException(409, "VERIFIED and FALSE_ALARM are set only through /verify and /reject "
                                 "so the verification decision is recorded.")
    try:
        transition(i.state, body.state)
    except InvalidTransition as exc:
        raise HTTPException(409, str(exc))
    i.state = body.state
    i.updated_at = datetime.now(timezone.utc)
    if body.state == "ACKNOWLEDGED":
        i.acknowledged_at = datetime.now(timezone.utc)
    if body.state == "RESOLVED":
        i.resolved_at = datetime.now(timezone.utc)
    write_audit(db, user.id, "incidents.status", "crash_incident", i.id,
                {"state": body.state}, client_ip(request))
    db.commit()
    db.refresh(i)
    return {"incident": serialize.incident(i)}


@router.post("/{incident_id}/evidence", status_code=201)
def add_evidence(incident_id: str, body: EvidenceAddRequest, request: Request,
                 db: Session = Depends(get_db), user=Depends(require_permission("incidents:write"))):
    i = db.query(CrashIncident).filter_by(id=incident_id).first()
    if not i:
        raise HTTPException(404, "Incident not found")
    if i.state in ("RESOLVED", "FALSE_ALARM"):
        raise HTTPException(409, f"Incident is {i.state} — evidence cannot be added")
    ev = IncidentEvidence(incident_id=i.id, signal_type=body.signal_type,
                          payload=json.dumps(body.details or {"recorded_by": user.email}),
                          confidence=body.confidence, source=body.source)
    db.add(ev)
    mongo_store.store_evidence_blob(incident_id, body.signal_type,
                                    {"details": body.details, "confidence": body.confidence,
                                     "raw_source": body.source, "recorded_by": user.email},
                                    user.email)  # best-effort; Postgres stays source of truth
    i.updated_at = datetime.now(timezone.utc)
    write_audit(db, user.id, "incidents.add_evidence", "crash_incident", i.id,
                {"signal_type": body.signal_type, "confidence": body.confidence}, client_ip(request))
    db.commit()
    return {"incident": serialize.incident(i)}


@router.post("/{incident_id}/verify")
def verify_incident(incident_id: str, body: VerifyRequest, request: Request,
                    db: Session = Depends(get_db), user=Depends(require_permission("incidents:verify"))):
    i = db.query(CrashIncident).filter_by(id=incident_id).first()
    if not i:
        raise HTTPException(404, "Incident not found")
    signals = [e.signal_type for e in db.query(IncidentEvidence).filter_by(incident_id=i.id)]
    decision = evaluate_verification(i.state, signals, operator_confirmed=body.operator_confirmed)
    old_state = i.state
    # Only VERIFIED/CORROBORATING/SUSPECTED results are applied; never demote out of terminal states
    if decision.new_state in ("VERIFIED", "CORROBORATING", "SUSPECTED"):
        i.state = decision.new_state
    i.updated_at = datetime.now(timezone.utc)
    write_audit(db, user.id, "incidents.verify", "crash_incident", i.id,
                {"old_state": old_state, "new_state": i.state, "note": body.note,
                 "signals": signals, "operator_confirmed": body.operator_confirmed},
                client_ip(request))
    if i.state == "VERIFIED":
        create_alert(db, level="critical", title="Crash VERIFIED",
                     message=f"Incident verified ({decision.reason}). Dispatcher action required.",
                     audience="all", road_segment_id=i.road_segment_id, incident_id=i.id)
    db.commit()
    db.refresh(i)
    return {"incident": serialize.incident(i), "decision": {
        "verified": decision.verified, "independent_signals": decision.independent_signals,
        "reason": decision.reason, "operator_confirmed": body.operator_confirmed}}


@router.post("/{incident_id}/reject")
def reject_incident(incident_id: str, body: RejectRequest, request: Request,
                    db: Session = Depends(get_db), user=Depends(require_permission("incidents:verify"))):
    i = db.query(CrashIncident).filter_by(id=incident_id).first()
    if not i:
        raise HTTPException(404, "Incident not found")
    if i.state in ("RESOLVED",):
        raise HTTPException(409, "Resolved incidents cannot be rejected")
    old_state = i.state
    i.state = "FALSE_ALARM"
    i.rejected_reason = body.reason
    i.updated_at = datetime.now(timezone.utc)
    write_audit(db, user.id, "incidents.reject", "crash_incident", i.id,
                {"old_state": old_state, "reason": body.reason}, client_ip(request))
    create_alert(db, level="info", title="Incident rejected as FALSE_ALARM",
                 message=f"Reason: {body.reason}. Audit trail preserved.",
                 audience="authority", road_segment_id=i.road_segment_id, incident_id=i.id)
    db.commit()
    db.refresh(i)
    return {"incident": serialize.incident(i)}


@router.post("/{incident_id}/secondary-hazard")
def secondary_hazard(incident_id: str, db: Session = Depends(get_db),
                     user=Depends(require_permission("incidents:write"))):
    """Broadcast a secondary-collision hazard warning for a verified/suspected crash."""
    i = db.query(CrashIncident).filter_by(id=incident_id).first()
    if not i:
        raise HTTPException(404, "Incident not found")
    create_alert(db, level="critical", title="Secondary hazard — reduce speed",
                 message=f"Crash reported near {i.lat:.4f},{i.lng:.4f}. Approach with extreme caution; expect stopped vehicles and responders.",
                 audience="driver", road_segment_id=i.road_segment_id, incident_id=i.id)
    db.commit()
    return {"message": "Secondary hazard warning broadcast (in-app + signage channel stub)",
            "incident_id": i.id}
