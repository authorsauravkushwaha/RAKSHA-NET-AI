"""Audit + alert helpers. Every state change that matters is recorded."""
from __future__ import annotations

import json
import logging

from sqlalchemy.orm import Session

from app.models import Alert, AuditLog, NotificationHistory

log = logging.getLogger("rakshanet.audit")


def write_audit(db: Session, user_id: str | None, action: str, entity: str = "",
                entity_id: str = "", details: dict | None = None, ip: str = "") -> None:
    db.add(AuditLog(user_id=user_id, action=action, entity=entity, entity_id=entity_id or "",
                    details=json.dumps(details or {}, default=str), ip_address=ip or ""))


def create_alert(db: Session, *, level: str, title: str, message: str, audience: str = "authority",
                 road_segment_id: str | None = None, incident_id: str | None = None,
                 broadcast_ws: bool = True) -> Alert:
    alert = Alert(level=level, title=title, message=message, audience=audience,
                  road_segment_id=road_segment_id, incident_id=incident_id)
    db.add(alert)
    db.flush()
    # WebSocket delivery is handled by the /ws/monitoring consumers polling recent
    # alerts; record the in-app notification here.
    db.add(NotificationHistory(alert_id=alert.id, channel="in_app", recipient=audience, status="delivered"))
    return alert
