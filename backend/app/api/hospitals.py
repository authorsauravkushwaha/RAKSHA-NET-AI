from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require_permission
from app.core.database import get_db
from app.models import Hospital, HospitalCapability
from app.schemas import HospitalCreate
from app.services import serialize
from app.services.audit import write_audit

router = APIRouter(prefix="/hospitals", tags=["hospitals"])


@router.get("")
def list_hospitals(db: Session = Depends(get_db), user=Depends(require_permission("hospitals:read"))):
    rows = db.query(Hospital).order_by(Hospital.name).all()
    return {"hospitals": [serialize.hospital(h) for h in rows],
            "simulated_count": sum(1 for h in rows if h.is_simulated), "total": len(rows)}


@router.post("", status_code=201)
def create_hospital(body: HospitalCreate, request: Request, db: Session = Depends(get_db),
                    user=Depends(require_permission("hospitals:write"))):
    h = Hospital(name=body.name, lat=body.lat, lng=body.lng, address=body.address,
                 ed_available=body.ed_available, trauma_capability=body.trauma_capability,
                 contact=body.contact, is_simulated=body.is_simulated,
                 last_availability_update=datetime.now(timezone.utc))
    db.add(h)
    db.flush()
    for cap in body.capabilities:
        db.add(HospitalCapability(hospital_id=h.id, capability=cap, available=True))
    write_audit(db, user.id, "hospitals.create", "hospital", h.id, {"name": body.name}, client_ip(request))
    db.commit()
    db.refresh(h)
    return {"hospital": serialize.hospital(h)}
