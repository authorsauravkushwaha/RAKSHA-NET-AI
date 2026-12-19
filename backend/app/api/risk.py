from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.config import get_settings
from app.core.database import get_db
from app.models import NearMissEvent, RiskAssessment, RoadSegment
from app.schemas import RiskEvaluateRequest
from app.services import serialize
from app.services.audit import create_alert
from app.services.risk_engine import (WEIGHT_VERSION, RiskConfig, RiskInput, calibration_status,
                                      evaluate_risk, risk_config_from_settings)

router = APIRouter(prefix="/risk", tags=["risk"])


def _thresholds():
    s = get_settings()
    return (s.risk_threshold_moderate, s.risk_threshold_high, s.risk_threshold_critical)


@router.post("/evaluate")
def evaluate(body: RiskEvaluateRequest, db: Session = Depends(get_db),
             user=Depends(require_permission("risk:evaluate"))):
    segment = None
    limit = body.speed_limit_kmh
    curvature = body.curvature
    if body.road_segment_id:
        segment = db.query(RoadSegment).filter_by(id=body.road_segment_id).first()
        if not segment:
            raise HTTPException(404, "Road segment not found")
        limit = limit or segment.speed_limit_kmh
        curvature = curvature or segment.curvature
        near30 = (db.query(NearMissEvent)
                  .filter(NearMissEvent.road_segment_id == segment.id,
                          NearMissEvent.created_at >= datetime.now(timezone.utc) - timedelta(days=30))
                  .count())
    else:
        near30 = body.near_misses_30d
    if limit is None:
        limit = 80
    inp = RiskInput(speed_kmh=body.speed_kmh, speed_limit_kmh=limit,
                    curvature=curvature or "gentle", visibility_m=body.visibility_m,
                    rainfall_mmph=body.rainfall_mmph, surface=body.surface,
                    traffic_density=body.traffic_density, closing_speed_kmh=body.closing_speed_kmh,
                    obstacle_distance_m=body.obstacle_distance_m, sudden_braking=body.sudden_braking,
                    near_misses_30d=near30, lit=body.lit, is_night=body.is_night,
                    gradient_percent=body.gradient_percent, confidence=body.confidence,
                    data_source=body.data_source, vehicle_class=body.vehicle_class,
                    speed_uncertainty_kmh=body.speed_uncertainty_kmh,
                    sensor_count=body.sensor_count)
    config: RiskConfig = risk_config_from_settings(_thresholds(), body.vehicle_class)
    res = evaluate_risk(inp, config=config)
    record = RiskAssessment(
        road_segment_id=segment.id if segment else None, risk_score=res.risk_score,
        category=res.category, factors=json.dumps([f.as_dict() for f in res.factors]),
        advisory_speed_kmh=res.advisory_speed_kmh, confidence=res.confidence,
        data_source=res.data_source, raw_score=res.raw_score,
        risk_probability=res.risk_probability,
        probability_calibrated=res.probability_calibrated,
        vehicle_class=res.vehicle_class)
    db.add(record)
    if res.risk_score >= _thresholds()[1] and segment:
        create_alert(db, level="danger" if res.risk_score < _thresholds()[2] else "critical",
                     title=f"High risk on {segment.name}",
                     message=res.explanation, audience="all", road_segment_id=segment.id)
    db.commit()
    db.refresh(record)
    return {"assessment": serialize.risk_assessment(record), "explanation": res.explanation,
            "weight_version": WEIGHT_VERSION,
            "risk_probability": res.risk_probability,
            "probability_calibrated": res.probability_calibrated,
            "calibration": calibration_status(),
            "vehicle_class": res.vehicle_class,
            "advisory_speed_basis": res.advisory_speed_basis,
            "stopping_distance_m": res.stopping_distance_m,
            "confidence_breakdown": res.confidence_breakdown,
            "thresholds": dict(zip(("moderate", "high", "critical"), res.thresholds)),
            "note": ("Advisory only. Never above the legal limit; not an official speed restriction. "
                     "risk_probability is calibrated only when probability_calibrated=true.")}


@router.get("/segments")
def risk_segments(db: Session = Depends(get_db), user=Depends(require_permission("risk:read"))):
    rows = db.query(RoadSegment).all()
    out = []
    for seg in rows:
        latest = (db.query(RiskAssessment).filter_by(road_segment_id=seg.id)
                  .order_by(RiskAssessment.created_at.desc()).first())
        out.append({"segment": serialize.road_segment(seg),
                    "latest_assessment": serialize.risk_assessment(latest) if latest else None})
    return {"segments": out}


@router.get("/hotspots")
def risk_hotspots(db: Session = Depends(get_db), user=Depends(require_permission("risk:read"))):
    from app.models import RiskHotspot
    rows = db.query(RiskHotspot).order_by(RiskHotspot.near_miss_count.desc()).all()
    return {"hotspots": [serialize.hotspot(h) for h in rows]}


@router.get("/history")
def risk_history(segment_id: str | None = Query(default=None), limit: int = 100,
                 db: Session = Depends(get_db), user=Depends(require_permission("risk:read"))):
    q = db.query(RiskAssessment)
    if segment_id:
        q = q.filter_by(road_segment_id=segment_id)
    rows = q.order_by(RiskAssessment.created_at.desc()).limit(min(limit, 500)).all()
    cfg = risk_config_from_settings(_thresholds())
    return {"assessments": [serialize.risk_assessment(r) for r in rows],
            "weight_version": WEIGHT_VERSION,
            "weights": cfg.weights,
            "thresholds": dict(zip(("moderate", "high", "critical"), cfg.thresholds)),
            "env_thresholds": cfg.env.as_dict(),
            "calibration": calibration_status()}
