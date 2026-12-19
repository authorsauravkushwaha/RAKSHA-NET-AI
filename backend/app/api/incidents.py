from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require_permission
from app.core.config import get_settings
from app.core.database import get_db
from app.models import CrashIncident, IncidentEvidence
from app.schemas import (EvidenceAddRequest, IncidentCreate, IncidentStatusPatch,
                         RejectRequest, VerifyRequest)
from app.services import idempotency, mongo_store, serialize
from app.services.audit import create_alert, write_audit
from app.services.crash_detection import (DEFAULT_FRESHNESS_SECONDS, DISPATCH_STATES,
                                          TERMINAL_STATES, EvidenceRecord,
                                          InvalidTransition, estimate_severity,
                                          estimate_victims, evidence_is_fresh,
                                          evaluate_verification, transition,
                                          verify_device_signature)

router = APIRouter(prefix="/incidents", tags=["incidents"])

# States in which a secondary-collision hazard warning may be broadcast.
ACTIVE_HAZARD_STATES = {"VERIFIED", "DISPATCH_PENDING", "ACKNOWLEDGED", "RESPONDING"}


def _device_secrets() -> dict[str, str]:
    raw = get_settings().evidence_device_secrets
    if not raw:
        return {}
    try:
        return {str(k): str(v) for k, v in json.loads(raw).items()}
    except json.JSONDecodeError:
        return {}


def _signature_state(device_id: str | None, payload: dict, signature: str | None) -> bool | None:
    """Verify an HMAC over the canonical evidence payload.

    Returns True/False when a secret exists for the device, None when no
    signature was supplied. Unsigned evidence is *recorded* as such; whether it
    may corroborate is decided by ``REQUIRE_SIGNED_EVIDENCE``.
    """
    secret = _device_secrets().get(device_id or "")
    if not signature:
        return None
    if not secret:
        return False
    return verify_device_signature(secret, json.dumps(payload, sort_keys=True,
                                                      separators=(",", ":")).encode(), signature)


def _evidence_records(db: Session, incident_id: str) -> list[EvidenceRecord]:
    rows = db.query(IncidentEvidence).filter_by(incident_id=incident_id).all()
    records: list[EvidenceRecord] = []
    for row in rows:
        observed = row.observed_at or row.created_at
        records.append(EvidenceRecord(
            signal_type=row.signal_type,
            device_id=row.device_id,
            confidence=float(row.confidence or 0.0),
            observed_at=observed,
            source=row.source or "simulated",
            signature_valid=row.signature_valid,
            payload=json.loads(row.payload or "{}"),
        ))
    return records


def _refresh_estimate(db: Session, incident: CrashIncident) -> None:
    # SessionLocal is autoflush=False, so pending evidence must be flushed first.
    db.flush()
    records = _evidence_records(db, incident.id)
    severity = estimate_severity(records)
    incident.severity = severity["severity"] if severity["severity"] != "unknown" else incident.severity
    incident.severity_basis = json.dumps(severity, default=str)
    victims = estimate_victims(records, reported_casualties=None,
                               vehicles_involved=incident.vehicles_involved)
    if victims is not None:
        incident.estimated_victims = victims


@router.post("", status_code=201)
def create_incident(body: IncidentCreate, request: Request,
                    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
                    db: Session = Depends(get_db),
                    user=Depends(require_permission("incidents:write"))):
    try:
        cached = idempotency.lookup(db, "POST /incidents", idempotency_key, body)
    except idempotency.IdempotencyConflict as exc:
        raise HTTPException(422, str(exc))
    if cached is not None:
        return cached

    base_confidence = body.signal_confidence if body.signal_type else 0.4
    incident = CrashIncident(
        road_segment_id=body.road_segment_id, lat=body.lat, lng=body.lng,
        state="SUSPECTED",
        severity="unknown",
        vehicles_involved=body.vehicles_involved,
        possible_blockage=body.possible_blockage,
        detection_confidence=base_confidence,
        source=body.source if body.source in ("manual", "telemetry", "camera", "radar",
                                              "connected_vehicle", "simulated") else "manual",
        description=body.description, reported_by=user.id)
    db.add(incident)
    db.flush()

    initial_provenance = {"recorded": False}
    if body.signal_type:
        payload = {"reported_via": "api", "device_id": body.signal_device_id,
                   "observed_at": (body.signal_observed_at or datetime.now(timezone.utc)).isoformat()}
        signature_valid = _signature_state(body.signal_device_id, payload, body.signal_signature)
        observed_at = body.signal_observed_at or datetime.now(timezone.utc)
        fresh = evidence_is_fresh(observed_at, window_seconds=get_settings().evidence_freshness_seconds)
        db.add(IncidentEvidence(incident_id=incident.id, signal_type=body.signal_type,
                                payload=json.dumps(payload),
                                confidence=body.signal_confidence,
                                source="simulated" if body.source == "simulated" else "real",
                                device_id=body.signal_device_id,
                                signature_valid=signature_valid,
                                observed_at=observed_at))
        initial_provenance = {
            "recorded": True,
            "device_id": body.signal_device_id,
            "signature_valid": signature_valid,
            "fresh": fresh,
            "note": ("Initial signal is user-attested; it counts as ONE source and can never "
                     "verify an incident on its own."),
        }

    if body.reported_casualties is not None:
        incident.estimated_victims = body.reported_casualties

    _refresh_estimate(db, incident)
    write_audit(db, user.id, "incidents.create", "crash_incident", incident.id,
                {"source": body.source, "description": body.description[:200],
                 "signal_provenance": initial_provenance}, client_ip(request))
    create_alert(db, level="danger", title="SUSPECTED crash reported",
                 message=f"{body.description[:160]} — awaiting corroboration or operator decision.",
                 audience="all", road_segment_id=body.road_segment_id, incident_id=incident.id)
    db.commit()
    db.refresh(incident)

    response = {
        "incident": serialize.incident(incident),
        "initial_signal_provenance": initial_provenance,
        "estimate": json.loads(incident.severity_basis or "{}"),
        "note": "SUSPECTED only. Requires ≥2 independent physical devices or operator confirmation to become VERIFIED.",
    }
    idempotency.record(db, "POST /incidents", idempotency_key, body, response, 201)
    db.commit()
    return response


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
                 idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
                 db: Session = Depends(get_db),
                 user=Depends(require_permission("incidents:write"))):
    i = db.query(CrashIncident).filter_by(id=incident_id).first()
    if not i:
        raise HTTPException(404, "Incident not found")
    if i.state in TERMINAL_STATES:
        raise HTTPException(409, f"Incident is {i.state} — evidence cannot be added")
    try:
        cached = idempotency.lookup(db, "POST /incidents/evidence", idempotency_key, body)
    except idempotency.IdempotencyConflict as exc:
        raise HTTPException(422, str(exc))
    if cached is not None:
        return cached

    observed_at = body.observed_at or datetime.now(timezone.utc)
    payload = {
        "device_id": body.device_id,
        "observed_at": observed_at.isoformat(),
        "details": body.details or {},
        "recorded_by": user.email,
    }
    signature_valid = _signature_state(body.device_id, payload, body.signature)
    if get_settings().require_signed_evidence and signature_valid is not True:
        raise HTTPException(422, "Device evidence must carry a valid signature "
                                 "(REQUIRE_SIGNED_EVIDENCE is enabled)")

    ev = IncidentEvidence(incident_id=i.id, signal_type=body.signal_type,
                          payload=json.dumps(payload, default=str),
                          confidence=body.confidence, source=body.source,
                          device_id=body.device_id, signature_valid=signature_valid,
                          observed_at=observed_at)
    db.add(ev)
    mongo_store.store_evidence_blob(incident_id, body.signal_type, payload, user.email)
    i.updated_at = datetime.now(timezone.utc)
    _refresh_estimate(db, i)
    write_audit(db, user.id, "incidents.add_evidence", "crash_incident", i.id,
                {"signal_type": body.signal_type, "confidence": body.confidence,
                 "device_id": body.device_id, "signature_valid": signature_valid,
                 "observed_at": observed_at.isoformat()}, client_ip(request))
    db.commit()
    db.refresh(i)

    response = {
        "incident": serialize.incident(i),
        "evidence_provenance": {
            "device_id": body.device_id,
            "signature_present": body.signature is not None,
            "signature_valid": signature_valid,
            "fresh": evidence_is_fresh(observed_at,
                                       window_seconds=get_settings().evidence_freshness_seconds),
            "independent_from_incident_creator": body.device_id is not None,
        },
        "estimate": json.loads(i.severity_basis or "{}"),
    }
    idempotency.record(db, "POST /incidents/evidence", idempotency_key, body, response, 201)
    db.commit()
    return response


@router.post("/{incident_id}/verify")
def verify_incident(incident_id: str, body: VerifyRequest, request: Request,
                    db: Session = Depends(get_db),
                    user=Depends(require_permission("incidents:verify"))):
    i = db.query(CrashIncident).filter_by(id=incident_id).first()
    if not i:
        raise HTTPException(404, "Incident not found")
    if i.state in TERMINAL_STATES:
        raise HTTPException(409, f"Incident is {i.state} (terminal) — verification cannot reopen it")

    settings = get_settings()
    records = _evidence_records(db, i.id)
    decision = evaluate_verification(
        i.state, records, operator_confirmed=body.operator_confirmed,
        freshness_seconds=settings.evidence_freshness_seconds or DEFAULT_FRESHNESS_SECONDS,
        require_signature=settings.require_signed_evidence)

    old_state = i.state
    if decision.new_state in ("VERIFIED", "CORROBORATING", "SUSPECTED", *DISPATCH_STATES):
        if decision.new_state != i.state:
            try:
                transition(i.state, decision.new_state)
            except InvalidTransition as exc:
                raise HTTPException(409, str(exc))
            i.state = decision.new_state
    i.updated_at = datetime.now(timezone.utc)
    _refresh_estimate(db, i)
    write_audit(db, user.id, "incidents.verify", "crash_incident", i.id,
                {"old_state": old_state, "new_state": i.state, "note": body.note,
                 "independent_sources": decision.independent_signals,
                 "fused_confidence": decision.fused_confidence,
                 "dropped": decision.dropped,
                 "operator_confirmed": body.operator_confirmed}, client_ip(request))
    if old_state != "VERIFIED" and i.state == "VERIFIED":
        create_alert(db, level="critical", title="Crash VERIFIED",
                     message=f"Incident verified ({decision.reason}). Dispatcher action required.",
                     audience="all", road_segment_id=i.road_segment_id, incident_id=i.id)
    db.commit()
    db.refresh(i)
    return {"incident": serialize.incident(i), "decision": {
        "verified": decision.verified,
        "independent_sources": decision.independent_signals,
        "fused_confidence": decision.fused_confidence,
        "dropped_evidence": decision.dropped,
        "reason": decision.reason,
        "operator_confirmed": body.operator_confirmed,
        "state_preserved": i.state in DISPATCH_STATES}}


@router.post("/{incident_id}/reject")
def reject_incident(incident_id: str, body: RejectRequest, request: Request,
                    db: Session = Depends(get_db), user=Depends(require_permission("incidents:verify"))):
    i = db.query(CrashIncident).filter_by(id=incident_id).first()
    if not i:
        raise HTTPException(404, "Incident not found")
    if i.state == "RESOLVED":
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
    """Broadcast a secondary-collision hazard warning for an ACTIVE crash."""
    i = db.query(CrashIncident).filter_by(id=incident_id).first()
    if not i:
        raise HTTPException(404, "Incident not found")
    if i.state not in ACTIVE_HAZARD_STATES:
        raise HTTPException(409, f"Incident is {i.state}; a secondary-hazard warning requires an "
                                 f"active incident ({', '.join(sorted(ACTIVE_HAZARD_STATES))})")
    create_alert(db, level="critical", title="Secondary hazard — reduce speed",
                 message=f"Crash reported near {i.lat:.4f},{i.lng:.4f}. Approach with extreme caution; expect stopped vehicles and responders.",
                 audience="driver", road_segment_id=i.road_segment_id, incident_id=i.id)
    write_audit(db, user.id, "incidents.secondary_hazard", "crash_incident", i.id,
                {"state": i.state}, "")
    db.commit()
    return {
        "message": "Secondary hazard warning generated",
        "incident_id": i.id,
        "delivery": {
            "in_app": "delivered",
            "websocket": "broadcast via /ws/monitoring poll of recent alerts",
            "roadside_signage": "not delivered — no physical sign controller is integrated "
                                "(documented limitation, audit item 56)",
            "mqtt": "not delivered — MQTT adapter is in stub mode unless MQTT_HOST is configured",
        },
    }
