"""Audit + alert helpers. Every state change that matters is recorded.

Audit entries are chained: each row stores ``prev_hash`` and
``entry_hash = SHA256(prev_hash || canonical_record)``. The chain is append-only
from the application's point of view, so deleting or editing a historical row
breaks verification (``verify_chain``). This is tamper-*evident*, not
tamper-*proof*: an attacker with database write access can recompute the whole
chain. Cryptographic anchoring to an external store (WORM bucket or a signed
daily digest) remains the documented next step.
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import Alert, AuditLog, NotificationHistory

log = logging.getLogger("rakshanet.audit")

GENESIS_HASH = "0" * 64
_chain_lock = threading.Lock()


def _canonical(entry: dict) -> bytes:
    return json.dumps(entry, sort_keys=True, separators=(",", ":"), default=str).encode()


def _entry_hash(prev_hash: str, entry: dict) -> str:
    return hashlib.sha256(prev_hash.encode() + _canonical(entry)).hexdigest()


def _last_entry(db: Session) -> AuditLog | None:
    return (db.query(AuditLog)
            .filter(AuditLog.entry_hash.isnot(None), AuditLog.entry_hash != "")
            .order_by(AuditLog.created_at.desc())
            .first())


def write_audit(db: Session, user_id: str | None, action: str, entity: str = "",
                entity_id: str = "", details: dict | None = None, ip: str = "") -> AuditLog:
    """Append a hash-chained audit entry (flushed so the next write chains on it)."""
    with _chain_lock:
        last = _last_entry(db)
        prev_hash = last.entry_hash if last is not None else GENESIS_HASH
        created_at = datetime.now(timezone.utc)
        body = {
            "user_id": user_id or "",
            "action": action,
            "entity": entity or "",
            "entity_id": entity_id or "",
            "details": details or {},
            "ip_address": ip or "",
            "created_at": created_at.isoformat(),
        }
        row = AuditLog(user_id=user_id, action=action, entity=entity or "",
                       entity_id=entity_id or "",
                       details=json.dumps(details or {}, default=str),
                       ip_address=ip or "", created_at=created_at,
                       prev_hash=prev_hash, entry_hash=_entry_hash(prev_hash, body))
        db.add(row)
        db.flush()
        return row


def verify_chain(db: Session, limit: int = 10000) -> dict:
    """Recompute the chain. Returns the first broken link, if any."""
    rows = (db.query(AuditLog)
            .filter(AuditLog.entry_hash.isnot(None), AuditLog.entry_hash != "")
            .order_by(AuditLog.created_at.asc())
            .limit(limit).all())
    prev = GENESIS_HASH
    for idx, row in enumerate(rows):
        body = {
            "user_id": row.user_id or "",
            "action": row.action,
            "entity": row.entity or "",
            "entity_id": row.entity_id or "",
            "details": json.loads(row.details or "{}"),
            "ip_address": row.ip_address or "",
            "created_at": (row.created_at if row.created_at.tzinfo
                           else row.created_at.replace(tzinfo=timezone.utc)).isoformat(),
        }
        expected = _entry_hash(prev, body)
        if row.prev_hash not in (prev, GENESIS_HASH) or row.entry_hash != expected:
            return {"valid": False, "checked": idx + 1, "broken_at": row.id,
                    "action": row.action, "reason": "hash mismatch or broken link"}
        prev = row.entry_hash
    return {"valid": True, "checked": len(rows), "head": prev,
            "note": "Tamper-evident chain only; external anchoring is still outstanding."}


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
