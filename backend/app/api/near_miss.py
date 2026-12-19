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
from app.services.audit import create_alert
from app.services.hotspots import refresh_hotspot
from app.services.near_miss import (ConflictInput, cell_key, compute_conflict,
                                    dedup_fingerprint, severity_for)

router = APIRouter(prefix="/near-misses", tags=["near-misses"])

HOTSPOT_WINDOW_DAYS = 30


@router.post("", status_code=201)
def create_near_miss(body: NearMissCreate, db: Session = Depends(get_db),
                     user=Depends(require_permission("near_miss:write"))):
    occurred = body.observed_at or datetime.now(timezone.utc)
    fingerprint = dedup_fingerprint(road_segment_id=body.road_segment_id,
                                    event_type=body.event_type,
                                    vehicle_a=body.vehicle_a, vehicle_b=body.vehicle_b,
                                    occurred_at=occurred, device_id=body.device_id,
                                    bucket_seconds=body.dedup_window_seconds)
    # De-duplication window: the same physical conflict reported twice (retry,
    # two gateways, overlapping sensors) is stored once.
    duplicate_window = occurred - timedelta(seconds=body.dedup_window_seconds)
    duplicate = (db.query(NearMissEvent)
                 .filter(NearMissEvent.dedup_key == fingerprint,
                         NearMissEvent.created_at >= duplicate_window)
                 .first())
    if duplicate is not None:
        return {"near_miss": serialize.near_miss(duplicate), "duplicate": True,
                "note": "Identical conflict fingerprint already recorded inside the de-duplication window."}

    fields = body.model_dump(exclude={"exposure_passes", "dedup_window_seconds", "observed_at"})
    ev = NearMissEvent(**fields, verification_status="unverified",
                       dedup_key=fingerprint, observed_at=occurred)
    db.add(ev)
    db.flush()

    # Unverified events do NOT move the hotspot. They are queued for review.
    create_alert(db, level="info",
                 title=f"Near-miss pending verification ({body.event_type})",
                 message=(f"Severity {body.severity}, confidence {body.confidence:.2f}. "
                          f"Segment {body.road_segment_id or 'n/a'}. Hotspot unchanged until verified."),
                 audience="authority", road_segment_id=body.road_segment_id)
    if body.exposure_passes is not None:
        # Exposure is only applied to the hotspot when the event is verified; here
        # we record it on the segment cell so the reviewer sees the denominator.
        key = cell_key(ev.lat, ev.lng)
        hotspot = (db.query(RiskHotspot)
                   .filter_by(road_segment_id=ev.road_segment_id, cell_key=key).first())
        if hotspot is not None:
            hotspot.exposure_passes = body.exposure_passes
    db.commit()
    db.refresh(ev)
    return {"near_miss": serialize.near_miss(ev), "duplicate": False,
            "dedup_key": fingerprint,
            "verification": "unverified — call POST /near-misses/{id}/verify to include it in hotspot statistics",
            "hotspot_updated": False}


@router.get("")
def list_near_misses(segment_id: str | None = None, severity: str | None = None,
                     event_type: str | None = None, verification_status: str | None = None,
                     limit: int = 100,
                     db: Session = Depends(get_db), user=Depends(require_permission("near_miss:read"))):
    q = db.query(NearMissEvent)
    if segment_id:
        q = q.filter_by(road_segment_id=segment_id)
    if severity:
        q = q.filter_by(severity=severity)
    if event_type:
        q = q.filter_by(event_type=event_type)
    if verification_status:
        q = q.filter_by(verification_status=verification_status)
    rows = q.order_by(NearMissEvent.created_at.desc()).limit(min(limit, 500)).all()
    return {"near_misses": [serialize.near_miss(e) for e in rows], "total": len(rows)}


@router.get("/heatmap")
def heatmap(db: Session = Depends(get_db), user=Depends(require_permission("near_miss:read"))):
    rows = db.query(RiskHotspot).order_by(RiskHotspot.near_miss_count.desc()).all()
    return {"hotspots": [serialize.hotspot(h) for h in rows],
            "method": ("Cell-level (~250 m) hotspot aggregation over a rolling 30-day window; "
                       "only verified events count; exposure_normalised=true when passes are known.")}


@router.post("/compute")
def compute(body: NearMissComputeRequest, user=Depends(require_permission("near_miss:read"))):
    comp = compute_conflict(ConflictInput(**body.model_dump()))
    return {
        "ttc_seconds": comp.ttc_seconds,
        "pet_seconds": comp.pet_seconds,
        "arrival_gap_seconds": comp.arrival_gap_seconds,
        "relative_speed_kmh": comp.relative_speed_kmh,
        "event_type": comp.event_type,
        "severity": severity_for(comp.event_type, comp.ttc_seconds, comp.pet_seconds),
        "confidence": comp.confidence,
        "confidence_basis": comp.confidence_basis,
        "notes": comp.notes,
        "disclaimer": ("Metrics are omitted when input data is insufficient — never interpolated. "
                       "PET uses observed conflict-point passage times; arrival-time gaps are "
                       "reported separately and are not PET."),
    }


@router.get("/{event_id}")
def get_near_miss(event_id: str, db: Session = Depends(get_db),
                  user=Depends(require_permission("near_miss:read"))):
    ev = db.query(NearMissEvent).filter_by(id=event_id).first()
    if not ev:
        raise HTTPException(404, "Near-miss event not found")
    return {"near_miss": serialize.near_miss(ev)}


@router.post("/{event_id}/verify")
def verify_near_miss(event_id: str, exposure_passes: int | None = None,
                     db: Session = Depends(get_db),
                     user=Depends(require_permission("near_miss:write"))):
    ev = db.query(NearMissEvent).filter_by(id=event_id).first()
    if not ev:
        raise HTTPException(404, "Near-miss event not found")
    if ev.verification_status == "rejected":
        raise HTTPException(409, "Rejected near-miss events cannot be verified")
    ev.verification_status = "verified"
    hotspot = None
    if ev.road_segment_id:
        seg = db.query(RoadSegment).filter_by(id=ev.road_segment_id).first()
        if seg:
            hotspot = refresh_hotspot(db, seg.id, ev.lat, ev.lng, exposure_passes)
    create_alert(db, level="danger" if ev.severity in ("high", "severe") else "caution",
                 title=f"Near-miss verified ({ev.event_type})",
                 message=(f"Severity {ev.severity}. Segment {ev.road_segment_id or 'n/a'}. "
                          "Hotspot statistics updated."),
                 audience="authority", road_segment_id=ev.road_segment_id)
    db.commit()
    db.refresh(ev)
    return {"near_miss": serialize.near_miss(ev),
            "hotspot": serialize.hotspot(hotspot) if hotspot else None}


@router.post("/{event_id}/reject")
def reject_near_miss(event_id: str, db: Session = Depends(get_db),
                     user=Depends(require_permission("near_miss:write"))):
    ev = db.query(NearMissEvent).filter_by(id=event_id).first()
    if not ev:
        raise HTTPException(404, "Near-miss event not found")
    ev.verification_status = "rejected"
    db.commit()
    return {"near_miss": serialize.near_miss(ev)}
