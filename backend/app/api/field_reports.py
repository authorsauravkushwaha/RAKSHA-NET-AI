"""Public intake is unverified; only reviewed, time-limited road advisories leave the queue."""
from datetime import timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import or_, update
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require_permission
from app.core.database import get_db
from app.models import FieldReport, utcnow
from app.services.audit import write_audit

router = APIRouter(prefix="/field-reports", tags=["field reports"])
ROAD = {"flooding", "poor_visibility", "obstruction", "road_damage", "roadworks"}
GATEWAY = {"power_cut", "resource_measurement", "adapter_issue", "other"}


class Submission(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    kind: Literal["road", "gateway"]
    category: str = Field(max_length=24)
    location: str = Field(min_length=3, max_length=120)
    details: str = Field(min_length=10, max_length=1000)
    urgent: bool = False
    lat: float | None = Field(default=None, ge=17.7, le=22.65)
    lng: float | None = Field(default=None, ge=81.3, le=87.65)

    @model_validator(mode="after")
    def check_category_and_pin(self):
        if self.kind == "road":
            if self.category not in ROAD or self.lat is None or self.lng is None:
                raise ValueError("Road reports need a valid hazard category and a map pin")
        elif self.category not in GATEWAY or self.lat is not None or self.lng is not None:
            raise ValueError("Gateway reports need a valid evidence category and no map coordinates")
        return self


class Review(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    decision: Literal["publish", "close"]
    note: str = Field(min_length=10, max_length=300)


@router.post("", status_code=201)
def submit(body: Submission, db: Session = Depends(get_db)):
    row = FieldReport(**body.model_dump())
    db.add(row)
    db.commit()
    return {"id": row.id, "status": row.status}


@router.get("/active")
def active(db: Session = Depends(get_db)):
    rows = db.query(FieldReport).filter_by(kind="road", status="published").filter(
        FieldReport.expires_at > utcnow()).order_by(FieldReport.created_at.desc()).limit(200).all()
    return {"reports": [{"id": row.id, "category": row.category, "lat": row.lat, "lng": row.lng,
                         "summary": row.review_note, "expires_at": row.expires_at.replace(tzinfo=timezone.utc)} for row in rows]}


@router.get("/queue")
def queue(db: Session = Depends(get_db), user=Depends(require_permission("roads:write"))):
    rows = db.query(FieldReport).filter(or_(FieldReport.status == "pending",
        (FieldReport.status == "published") & (FieldReport.expires_at > utcnow()))).order_by(
        (FieldReport.status == "pending").desc(), FieldReport.urgent.desc(), FieldReport.created_at.asc()).limit(200).all()
    return {"reports": [{name: getattr(row, name) for name in (
        "id", "kind", "category", "location", "details", "urgent", "lat", "lng", "status", "created_at", "expires_at"
    )} for row in rows]}


@router.patch("/{report_id}")
def review(report_id: str, body: Review, request: Request, db: Session = Depends(get_db),
           user=Depends(require_permission("roads:write"))):
    row = db.get(FieldReport, report_id)
    if row is None:
        raise HTTPException(404, "Report not found")
    if body.decision == "publish" and row.kind != "road":
        raise HTTPException(422, "Gateway evidence cannot be published to the road map")
    status = "published" if body.decision == "publish" else "closed"
    previous = ("pending",) if body.decision == "publish" else ("pending", "published")
    result = db.execute(update(FieldReport).where(FieldReport.id == report_id, FieldReport.status.in_(previous)).values(
        status=status, review_note=body.note, expires_at=utcnow() + timedelta(hours=4) if status == "published" else None))
    if not result.rowcount:
        raise HTTPException(409, "Report already reviewed; refresh the queue")
    write_audit(db, user.id, "field_report." + status, "field_report", report_id, {}, client_ip(request))
    db.commit()
    return {"status": status}
