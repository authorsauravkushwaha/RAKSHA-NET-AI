from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.models import NearMissEvent, RiskHotspot, RoadSegment
from app.schemas import NearMissComputeRequest, NearMissCreate
from app.services import serialize
from app.services.near_miss import ConflictInput, compute_conflict, hotspot_recommendation, severity_from_ttc
from app.services.audit import create_alert

router = APIRouter(prefix="/near-misses", tags=["near-misses"])


@router.post("", status_code=201)
def create_near_miss(body: NearMissCreate, db: Session = Depends(get_db),
                     user=Depends(require_permission("near_miss:write"))):
    ev = NearMissEvent(**body.model_dump(), verification_status="unverified")
    db.add(ev)
    db.flush()
    # Update/create hotspot for the segment
    if body.road_segment_id:
        seg = db.query(RoadSegment).filter_by(id=body.road_segment_id).first()
        if seg:
            _upsert_hotspot(db, seg, body.lat, body.lng, body.event_type, body.severity)
    create_alert(db, level="danger" if body.severity in ("high", "severe") else "caution",
                 title=f"Near-miss recorded ({body.event_type})",
                 message=f"Severity {body.severity}, confidence {body.confidence:.2f}. Segment {body.road_segment_id or 'n/a'}.",
                 audience="authority", road_segment_id=body.road_segment_id)
    db.commit()
    db.refresh(ev)
    return {"near_miss": serialize.near_miss(ev)}


def _upsert_hotspot(db: Session, seg, lat, lng, event_type, severity):
    weight = {"low": 1, "moderate": 2, "high": 3, "severe": 4}.get(severity, 2)
    hotspot = db.query(RiskHotspot).filter_by(road_segment_id=seg.id).first()
    if hotspot is None:
        hotspot = RiskHotspot(road_segment_id=seg.id, lat=lat, lng=lng, near_miss_count=1,
                              severity_weight=weight, dominant_event_type=event_type,
                              last_event_at=datetime.now(timezone.utc))
        db.add(hotspot)
    else:
        hotspot.near_miss_count += 1
        hotspot.severity_weight += weight
        hotspot.dominant_event_type = event_type
        hotspot.last_event_at = datetime.now(timezone.utc)
    hotspot.recommendation = hotspot_recommendation(hotspot.near_miss_count, hotspot.dominant_event_type)


@router.get("")
def list_near_misses(segment_id: str | None = None, severity: str | None = None,
                     event_type: str | None = None, limit: int = 100,
                     db: Session = Depends(get_db), user=Depends(require_permission("near_miss:read"))):
    q = db.query(NearMissEvent)
    if segment_id:
        q = q.filter_by(road_segment_id=segment_id)
    if severity:
        q = q.filter_by(severity=severity)
    if event_type:
        q = q.filter_by(event_type=event_type)
    rows = q.order_by(NearMissEvent.created_at.desc()).limit(min(limit, 500)).all()
    return {"near_misses": [serialize.near_miss(e) for e in rows], "total": len(rows)}


@router.get("/heatmap")
def heatmap(db: Session = Depends(get_db), user=Depends(require_permission("near_miss:read"))):
    rows = db.query(RiskHotspot).order_by(RiskHotspot.near_miss_count.desc()).all()
    return {"hotspots": [serialize.hotspot(h) for h in rows]}


@router.post("/compute")
def compute(body: NearMissComputeRequest, user=Depends(require_permission("near_miss:read"))):
    comp = compute_conflict(ConflictInput(**body.model_dump()))
    return {
        "ttc_seconds": comp.ttc_seconds,
        "pet_seconds": comp.pet_seconds,
        "relative_speed_kmh": comp.relative_speed_kmh,
        "event_type": comp.event_type,
        "severity": severity_from_ttc(comp.ttc_seconds if comp.ttc_seconds is not None else comp.pet_seconds),
        "confidence": comp.confidence,
        "notes": comp.notes,
        "disclaimer": "Metrics are omitted when input data is insufficient — never interpolated silently.",
    }


@router.get("/{event_id}")
def get_near_miss(event_id: str, db: Session = Depends(get_db),
                  user=Depends(require_permission("near_miss:read"))):
    ev = db.query(NearMissEvent).filter_by(id=event_id).first()
    if not ev:
        raise HTTPException(404, "Near-miss event not found")
    return {"near_miss": serialize.near_miss(ev)}


@router.post("/{event_id}/verify")
def verify_near_miss(event_id: str, db: Session = Depends(get_db),
                     user=Depends(require_permission("near_miss:write"))):
    ev = db.query(NearMissEvent).filter_by(id=event_id).first()
    if not ev:
        raise HTTPException(404, "Near-miss event not found")
    ev.verification_status = "verified"
    db.commit()
    return {"near_miss": serialize.near_miss(ev)}
