from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.models import Alert
from app.schemas import AlertAckRequest
from app.services import serialize
from app.services.audit import write_audit

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("")
def list_alerts(level: str | None = Query(default=None), unacknowledged: bool = False,
                limit: int = 100, db: Session = Depends(get_db),
                user=Depends(require_permission("alerts:read"))):
    q = db.query(Alert)
    if level:
        q = q.filter_by(level=level)
    if unacknowledged:
        q = q.filter_by(acknowledged=False)
    rows = q.order_by(Alert.created_at.desc()).limit(min(limit, 500)).all()
    return {"alerts": [serialize.alert(a) for a in rows]}


@router.post("/{alert_id}/ack")
def ack_alert(alert_id: str, body: AlertAckRequest, db: Session = Depends(get_db),
              user=Depends(require_permission("alerts:write"))):
    a = db.query(Alert).filter_by(id=alert_id).first()
    if not a:
        raise HTTPException(404, "Alert not found")
    a.acknowledged = body.acknowledged
    write_audit(db, user.id, "alerts.ack", "alert", a.id, {"acknowledged": body.acknowledged})
    db.commit()
    return {"alert": serialize.alert(a)}
