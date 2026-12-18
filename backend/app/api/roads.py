from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core.database import get_db
from app.models import NearMissEvent, RoadSegment, RiskAssessment
from app.schemas import RoadSegmentCreate
from app.services import serialize
from app.services.audit import write_audit

router = APIRouter(prefix="/roads", tags=["roads"])


@router.get("")
def list_roads(db: Session = Depends(get_db), user=Depends(require_permission("roads:read"))):
    rows = db.query(RoadSegment).order_by(RoadSegment.code).all()
    return {"roads": [serialize.road_segment(r) for r in rows], "total": len(rows)}


@router.post("", status_code=201)
def create_road(body: RoadSegmentCreate, db: Session = Depends(get_db),
                user=Depends(require_permission("roads:write"))):
    if db.query(RoadSegment).filter_by(code=body.code).first():
        raise HTTPException(409, "Road segment code already exists")
    r = RoadSegment(**body.model_dump(), is_demo=False)
    db.add(r)
    write_audit(db, user.id, "roads.create", "road_segment", "", {"code": body.code})
    db.commit()
    db.refresh(r)
    return {"road": serialize.road_segment(r)}


@router.get("/{road_id}")
def get_road(road_id: str, db: Session = Depends(get_db), user=Depends(require_permission("roads:read"))):
    r = db.query(RoadSegment).filter_by(id=road_id).first()
    if not r:
        raise HTTPException(404, "Road segment not found")
    return {"road": serialize.road_segment(r)}


@router.get("/{road_id}/risk")
def road_risk(road_id: str, db: Session = Depends(get_db), user=Depends(require_permission("risk:read"))):
    r = db.query(RoadSegment).filter_by(id=road_id).first()
    if not r:
        raise HTTPException(404, "Road segment not found")
    latest = (db.query(RiskAssessment).filter_by(road_segment_id=road_id)
              .order_by(RiskAssessment.created_at.desc()).first())
    history = (db.query(RiskAssessment).filter_by(road_segment_id=road_id)
               .order_by(RiskAssessment.created_at.desc()).limit(20).all())
    return {"road": serialize.road_segment(r),
            "latest_assessment": serialize.risk_assessment(latest) if latest else None,
            "history": [serialize.risk_assessment(h) for h in history]}


@router.get("/{road_id}/near-misses")
def road_near_misses(road_id: str, db: Session = Depends(get_db), user=Depends(require_permission("near_miss:read"))):
    r = db.query(RoadSegment).filter_by(id=road_id).first()
    if not r:
        raise HTTPException(404, "Road segment not found")
    events = (db.query(NearMissEvent).filter_by(road_segment_id=road_id)
              .order_by(NearMissEvent.created_at.desc()).limit(50).all())
    return {"road": serialize.road_segment(r), "near_misses": [serialize.near_miss(e) for e in events]}
