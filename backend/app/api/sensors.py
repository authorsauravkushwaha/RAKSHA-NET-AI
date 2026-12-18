from __future__ import annotations

import logging

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require_permission
from app.core.database import get_db
from app.models import Sensor, SensorHeartbeat, TelemetryEvent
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


@router.post("/telemetry", status_code=201)
def ingest_telemetry(body: TelemetryIngest, db: Session = Depends(get_db),
                     user=Depends(require_permission("sensors:write"))):
    sensor = db.query(Sensor).filter_by(code=body.sensor_code).first() if body.sensor_code else None
    t = TelemetryEvent(sensor_id=sensor.id if sensor else None,
                       road_segment_id=body.road_segment_id or (sensor.road_segment_id if sensor else None),
                       vehicle_track_id=body.vehicle_track_id, vehicle_type=body.vehicle_type,
                       speed_kmh=body.speed_kmh, heading_deg=body.heading_deg,
                       lat=body.lat, lng=body.lng, event_type=body.event_type, raw_source=body.raw_source)
    db.add(t)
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
