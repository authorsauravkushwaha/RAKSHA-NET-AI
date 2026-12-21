from __future__ import annotations

import hashlib
import hmac
import logging
import secrets

import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import bearer, client_ip, get_current_user, require_permission
from app.core.roles import has_permission
from app.core.database import get_db
from app.models import RoadSegment, Sensor, SensorHeartbeat, TelemetryEvent
from app.services import cassandra_store
from app.schemas import SensorCreate, TelemetryIngest
from app.services import serialize
from app.services.audit import write_audit

log = logging.getLogger("rakshanet.api.sensors")

router = APIRouter(tags=["sensors"])


@router.get("/sensors")
def list_sensors(db: Session = Depends(get_db), user=Depends(require_permission("sensors:read"))):
    rows = db.query(Sensor).order_by(Sensor.code).all()
    return {"sensors": [serialize.sensor(s) for s in rows],
            "simulated_count": sum(1 for s in rows if s.is_simulated),
            "total": len(rows)}


@router.post("/sensors", status_code=201)
def create_sensor(body: SensorCreate, request: Request, db: Session = Depends(get_db),
                  user=Depends(require_permission("sensors:write"))):
    if db.query(Sensor).filter_by(code=body.code).first():
        raise HTTPException(409, "Sensor code already exists")
    s = Sensor(**body.model_dump(), status="online", last_heartbeat=datetime.now(timezone.utc))
    db.add(s)
    write_audit(db, user.id, "sensors.create", "sensor", "", {"code": body.code}, client_ip(request))
    db.commit()
    db.refresh(s)
    return {"sensor": serialize.sensor(s)}


@router.post("/sensors/{sensor_id}/device-credential", status_code=201)
def provision_device_credential(sensor_id: str, request: Request, rotate: bool = False,
                                db: Session = Depends(get_db),
                                user=Depends(require_permission("sensors:write"))):
    """Provision (or rotate) a per-device secret.

    The secret is returned **once**; only its SHA-256 digest is stored, so a
    database leak cannot be replayed against the telemetry endpoint. Once a
    sensor has a credential, posts that name it must present
    ``X-Device-Secret`` — this binds the payload to the physical device rather
    than to a human operator's token alone. Vehicle devices can report without
    a human token, but cannot attest real telemetry or manage the registry.
    """
    s = db.query(Sensor).filter_by(id=sensor_id).first()
    if not s:
        raise HTTPException(404, "Sensor not found")
    if s.device_secret_hash and not rotate:
        raise HTTPException(409, "Sensor already has a device credential; pass ?rotate=true to replace it")
    secret = secrets.token_urlsafe(32)
    s.device_secret_hash = hashlib.sha256(secret.encode()).hexdigest()
    write_audit(db, user.id, "sensors.device_credential", "sensor", s.id,
                {"code": s.code, "rotated": bool(rotate)}, client_ip(request))
    db.commit()
    return {"sensor_code": s.code,
            "device_secret": secret,
            "note": "Store this on the device now — it is not retrievable again. "
                    "Send it as the X-Device-Secret header with telemetry posts."}


@router.delete("/sensors/{sensor_id}/device-credential")
def revoke_device_credential(sensor_id: str, request: Request, db: Session = Depends(get_db),
                             user=Depends(require_permission("sensors:write"))):
    s = db.query(Sensor).filter_by(id=sensor_id).first()
    if not s:
        raise HTTPException(404, "Sensor not found")
    s.device_secret_hash = None
    write_audit(db, user.id, "sensors.device_credential_revoked", "sensor", s.id,
                {"code": s.code}, client_ip(request))
    db.commit()
    return {"sensor_code": s.code, "revoked": True}


@router.get("/sensors/{sensor_id}")
def get_sensor(sensor_id: str, db: Session = Depends(get_db), user=Depends(require_permission("sensors:read"))):
    s = db.query(Sensor).filter_by(id=sensor_id).first()
    if not s:
        raise HTTPException(404, "Sensor not found")
    heartbeats = (db.query(SensorHeartbeat).filter_by(sensor_id=s.id)
                  .order_by(SensorHeartbeat.created_at.desc()).limit(20).all())
    return {"sensor": serialize.sensor(s),
            "heartbeats": [{"id": h.id, "status": h.status, "metrics": serialize.jload(h.metrics, {}),
                            "created_at": serialize.ts(h.created_at)} for h in heartbeats]}


class HeartbeatIn(BaseModel):
    status: str = "online"                       # online | degraded | offline
    metrics: dict = Field(default_factory=dict)  # free-form: queued, failed_publish, raw_source_default, ...


def _has_device_secret(request: Request, sensor: Sensor | None) -> bool:
    presented = request.headers.get("x-device-secret", "")
    return bool(presented and sensor and sensor.device_secret_hash and hmac.compare_digest(
        hashlib.sha256(presented.encode()).hexdigest(), sensor.device_secret_hash,
    ))


def _reporter(request: Request, sensor: Sensor | None, db: Session, credentials):
    if credentials is None and request.headers.get("x-device-secret") is not None:
        if not _has_device_secret(request, sensor) or sensor.sensor_type != "vehicle":
            raise HTTPException(403, "Invalid vehicle credential")
        return None
    user = get_current_user(credentials, db)
    if not has_permission(user.role.name if user.role else "", "sensors:write"):
        raise HTTPException(403, "Missing sensors:write permission")
    return user


@router.post("/sensors/heartbeat", status_code=202)
def sensor_heartbeat(body: HeartbeatIn, request: Request, db: Session = Depends(get_db),
                     credentials=Depends(bearer)):
    """Update the named sensor using operator or vehicle-scoped credentials."""
    sensor_code = (body.metrics or {}).get("sensor_code") or (body.metrics or {}).get("node_id")
    s = db.query(Sensor).filter_by(code=sensor_code).first() if isinstance(sensor_code, str) else None
    _reporter(request, s, db, credentials)
    if not s:
        raise HTTPException(422, {"detail": "heartbeat needs metrics.sensor_code of a registered sensor"})
    s.status = body.status if body.status in ("online", "degraded", "offline") else "online"
    s.last_heartbeat = datetime.now(timezone.utc)
    db.add(SensorHeartbeat(sensor_id=s.id, status=s.status, metrics=json.dumps(body.metrics or {}, default=str)))
    db.commit()
    return {"status": s.status, "sensor_code": s.code, "received_at": serialize.ts(s.last_heartbeat)}


@router.post("/telemetry", status_code=201)
def ingest_telemetry(body: TelemetryIngest, request: Request, db: Session = Depends(get_db),
                     credentials=Depends(bearer)):
    sensor = db.query(Sensor).filter_by(code=body.sensor_code).first() if body.sensor_code else None
    user = _reporter(request, sensor, db, credentials)
    if body.sensor_code and not sensor:
        raise HTTPException(404, f"Sensor {body.sensor_code} is not registered")
    if sensor is not None and sensor.device_secret_hash and not _has_device_secret(request, sensor):
        raise HTTPException(403, "Device credential missing or invalid for this sensor_code.")
    if user is None:
        expected_source = "simulated" if sensor.is_simulated else "estimated"
        if body.raw_source != expected_source:
            raise HTTPException(403, f"Vehicle credential may only report {expected_source} telemetry")
        if body.road_segment_id or body.road_segment_code:
            raise HTTPException(403, "Vehicle credential may not override its registered road segment")
    segment_id = body.road_segment_id
    if body.road_segment_code:
        seg = db.query(RoadSegment).filter_by(code=body.road_segment_code).first()
        if not seg:
            raise HTTPException(404, f"Road segment {body.road_segment_code} not found")
        segment_id = seg.id
    meta = dict(body.meta)
    # ---- provenance contract: 'real' must be traceable to a real instrument + calibration
    if body.raw_source == "real":
        problems = []
        if not sensor:
            problems.append("sensor_code of a registered non-simulated sensor")
        elif sensor.is_simulated:
            problems.append(f"sensor {sensor.code} is flagged is_simulated=true")
        if body.observed_at is None:
            problems.append("observed_at (producer timestamp)")
        if body.speed_kmh is not None and not (meta.get("method") and meta.get("calibration_ref")):
            problems.append("meta.method and meta.calibration_ref for a measured speed")
        if problems:
            raise HTTPException(422, {"detail": "raw_source=real refused — field data needs provenance",
                                      "missing": problems,
                                      "hint": "Send as raw_source=estimated/uploaded, or fix provenance. "
                                              "See docs/pilot-protocol.md"})
    observed = body.observed_at
    if observed is not None and observed.tzinfo is None:
        observed = observed.replace(tzinfo=timezone.utc)
    if observed is not None and observed > datetime.now(timezone.utc) + timedelta(minutes=5):
        raise HTTPException(422, "observed_at is in the future")
    t = TelemetryEvent(sensor_id=sensor.id if sensor else None,
                       road_segment_id=segment_id or (sensor.road_segment_id if sensor else None),
                       vehicle_track_id=body.vehicle_track_id, vehicle_type=body.vehicle_type,
                       speed_kmh=body.speed_kmh, heading_deg=body.heading_deg,
                       lat=body.lat, lng=body.lng, event_type=body.event_type, raw_source=body.raw_source,
                       observed_at=observed, meta=json.dumps(meta, default=str))
    db.add(t)
    if body.raw_source == "real":
        # Field data is an attestation by an authorized user: record who vouched for it.
        db.flush()
        write_audit(db, user.id, "telemetry.ingest_real", "telemetry_event", t.id,
                    {"sensor_code": sensor.code if sensor else None, "method": meta.get("method"),
                     "calibration_ref": meta.get("calibration_ref")}, client_ip(request))
    if sensor:
        sensor.last_heartbeat = datetime.now(timezone.utc)
        if sensor.status == "offline":
            sensor.status = "online"
    db.commit()
    try:  # best-effort append to Cassandra time-series sink (Postgres stays system of record)
        cassandra_store.write_telemetry({"sensor_code": body.sensor_code, "observed_at": t.created_at,
                                         "vehicle_track_id": body.vehicle_track_id, "vehicle_type": body.vehicle_type,
                                         "speed_kmh": body.speed_kmh, "event_type": body.event_type,
                                         "raw_source": body.raw_source})
    except Exception as exc:
        log.warning("Cassandra append failed (soft-fail; Postgres kept row): %s", exc)
    db.refresh(t)
    return {"telemetry": serialize.telemetry(t),
            "cassandra": cassandra_store.mode()}


@router.get("/telemetry/latest")
def latest_telemetry(limit: int = 50, db: Session = Depends(get_db),
                     user=Depends(require_permission("sensors:read"))):
    limit = min(max(1, limit), 500)
    rows = db.query(TelemetryEvent).order_by(TelemetryEvent.created_at.desc()).limit(limit).all()
    return {"telemetry": [serialize.telemetry(t) for t in rows]}
