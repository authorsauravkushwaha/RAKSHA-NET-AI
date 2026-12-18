"""MongoDB evidence store — additive to Postgres IncidentEvidence."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core.database import get_db
from app.models import CrashIncident
from app.services import mongo_store

router = APIRouter(prefix="/evidence", tags=["evidence"])


@router.get("/{incident_id}")
def list_blobs(incident_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    if not db.query(CrashIncident).filter_by(id=incident_id).first():
        raise HTTPException(404, "Incident not found")
    if not mongo_store.mongo_available():
        raise HTTPException(503, "Evidence blob store (MongoDB) not configured — "
                                 "Postgres IncidentEvidence remains the system of record")
    return {"incident_id": incident_id, "blobs": mongo_store.list_evidence_blobs(incident_id),
            "provider": mongo_store.mode()}


@router.get("/status/mongo")
def mongo_status(user=Depends(require_permission("settings:write"))):
    return mongo_store.ping_report()
