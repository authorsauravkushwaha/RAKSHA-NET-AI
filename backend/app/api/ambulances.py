from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require_permission
from app.core.database import get_db
from app.models import Ambulance, AmbulanceLocation
from app.schemas import AmbulanceCreate, AmbulanceLocationPatch
from app.services import serialize
from app.services.audit import write_audit

router = APIRouter(prefix="/ambulances", tags=["ambulances"])


@router.get("")
def list_ambulances(db: Session = Depends(get_db), user=Depends(require_permission("ambulances:read"))):
    rows = db.query(Ambulance).order_by(Ambulance.code).all()
    return {"ambulances": [serialize.ambulance(a) for a in rows],
            "simulated_count": sum(1 for a in rows if a.is_simulated), "total": len(rows)}


@router.post("", status_code=201)
def create_ambulance(body: AmbulanceCreate, request: Request, db: Session = Depends(get_db),
                     user=Depends(require_permission("ambulances:write"))):
    if db.query(Ambulance).filter_by(code=body.code).first():
        raise HTTPException(409, "Ambulance code already exists")
    a = Ambulance(code=body.code, vehicle_type=body.vehicle_type, lat=body.lat, lng=body.lng,
                  capabilities=json.dumps(body.capabilities), is_simulated=body.is_simulated,
                  availability="available", response_status="idle")
    db.add(a)
    write_audit(db, user.id, "ambulances.create", "ambulance", "", {"code": body.code}, client_ip(request))
    db.commit()
    db.refresh(a)
    return {"ambulance": serialize.ambulance(a)}


@router.patch("/{ambulance_id}/location")
def update_location(ambulance_id: str, body: AmbulanceLocationPatch, db: Session = Depends(get_db),
                    user=Depends(require_permission("ambulances:write"))):
    a = db.query(Ambulance).filter_by(id=ambulance_id).first()
    if not a:
        raise HTTPException(404, "Ambulance not found")
    a.lat, a.lng = body.lat, body.lng
    a.last_location_update = datetime.now(timezone.utc)
    db.add(AmbulanceLocation(ambulance_id=a.id, lat=body.lat, lng=body.lng))
    db.commit()
    db.refresh(a)
    return {"ambulance": serialize.ambulance(a)}
