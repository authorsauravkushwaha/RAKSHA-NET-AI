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
            "simulated_count": sum(1 for h in rows if h.is_simulated), "total": len(rows),
            "availability_note": ("ed_beds_available is only trustworthy when availability_source is "
                                  "'facility_feed' or 'operator' and recent.")}


@router.post("", status_code=201)
def create_hospital(body: HospitalCreate, request: Request, db: Session = Depends(get_db),
                    user=Depends(require_permission("hospitals:write"))):
    now = datetime.now(timezone.utc)
    h = Hospital(name=body.name, lat=body.lat, lng=body.lng, address=body.address,
                 ed_available=body.ed_available, trauma_capability=body.trauma_capability,
                 contact=body.contact, is_simulated=body.is_simulated,
                 ed_beds_available=body.ed_beds_available, ed_capacity=body.ed_capacity,
                 diversion=body.diversion, availability_source=body.availability_source,
                 last_availability_update=now)
    db.add(h)
    db.flush()
    for cap in body.capabilities:
        db.add(HospitalCapability(hospital_id=h.id, capability=cap, available=True,
                                  verified_at=now, source=body.availability_source))
    write_audit(db, user.id, "hospitals.create", "hospital", h.id,
                {"name": body.name, "ed_beds_available": body.ed_beds_available,
                 "source": body.availability_source}, client_ip(request))
    db.commit()
    db.refresh(h)
    return {"hospital": serialize.hospital(h)}


@router.patch("/{hospital_id}/capacity")
def update_capacity(hospital_id: str, request: Request, db: Session = Depends(get_db),
                    ed_available: bool | None = None,
                    ed_beds_available: int | None = None,
                    ed_capacity: int | None = None,
                    diversion: bool | None = None,
                    source: str = "operator",
                    user=Depends(require_permission("hospitals:write"))):
    """Update the live capacity picture (operator or facility feed).

    A boolean is accepted but treated as the weakest signal; beds are what the
    scorer actually uses when present.
    """
    h = db.query(Hospital).filter_by(id=hospital_id).first()
    if not h:
        raise HTTPException(404, "Hospital not found")
    if source not in ("operator", "facility_feed", "demo_seed"):
        raise HTTPException(422, "source must be operator|facility_feed|demo_seed")
    changes = {}
    if ed_available is not None:
        h.ed_available = ed_available
        changes["ed_available"] = ed_available
    if ed_beds_available is not None:
        h.ed_beds_available = ed_beds_available
        changes["ed_beds_available"] = ed_beds_available
    if ed_capacity is not None:
        h.ed_capacity = ed_capacity
        changes["ed_capacity"] = ed_capacity
    if diversion is not None:
        h.diversion = diversion
        changes["diversion"] = diversion
    h.availability_source = source
    h.last_availability_update = datetime.now(timezone.utc)
    write_audit(db, user.id, "hospitals.capacity", "hospital", h.id,
                {"changes": changes, "source": source}, client_ip(request))
    db.commit()
    db.refresh(h)
    return {"hospital": serialize.hospital(h)}


@router.patch("/{hospital_id}/capabilities/{capability}")
def update_capability(hospital_id: str, capability: str, request: Request,
                      available: bool = True, source: str = "operator",
                      db: Session = Depends(get_db),
                      user=Depends(require_permission("hospitals:write"))):
    """Re-verify a capability tag so scoring never relies on stale data."""
    if not db.query(Hospital).filter_by(id=hospital_id).first():
        raise HTTPException(404, "Hospital not found")
    row = (db.query(HospitalCapability)
           .filter_by(hospital_id=hospital_id, capability=capability).first())
    now = datetime.now(timezone.utc)
    if row is None:
        row = HospitalCapability(hospital_id=hospital_id, capability=capability)
        db.add(row)
    row.available = available
    row.verified_at = now
    row.source = source
    write_audit(db, user.id, "hospitals.capability", "hospital", hospital_id,
                {"capability": capability, "available": available, "source": source},
                client_ip(request))
    db.commit()
    return {"hospital_id": hospital_id, "capability": capability, "available": available,
            "verified_at": now.isoformat(), "source": source}
