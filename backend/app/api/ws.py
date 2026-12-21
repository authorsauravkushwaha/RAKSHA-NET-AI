"""WebSocket endpoint streaming live monitoring events.

Consumers receive a JSON message whenever new alerts / incident updates /
telemetry appear. This is a poll-based fan-out over the relational DB —
good enough for a demo-scale deployment; swap for Redis pub/sub at scale.
"""
from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.api.deps import account_enabled
from app.core.database import SessionLocal
from app.core.roles import has_permission
from app.core.security import decode_token
from app.models import Alert, CrashIncident, TelemetryEvent, User
from app.services import sessions
from app.services.serialize import alert as alert_json, ts

router = APIRouter(tags=["realtime"])


@router.websocket("/ws/monitoring")
async def monitoring_ws(websocket: WebSocket):
    token = websocket.query_params.get("token", "")
    payload = decode_token(token, "access")
    if not payload:
        await websocket.close(code=4401, reason="Invalid token")
        return
    with SessionLocal() as db:
        user = db.get(User, payload.get("sub")) if payload.get("sub") else None
        allowed = account_enabled(user) and not sessions.is_access_revoked(payload.get("jti"))
        role = user.role.name if allowed and user.role else ""
    if not allowed:
        await websocket.close(code=4401, reason="Account unavailable")
        return
    # Incident coordinates are sensitive: only roles with incidents:read see them.
    show_incidents = has_permission(role, "incidents:read")
    await websocket.accept()
    last_alert_ts = None
    last_incident_ts = None
    try:
        while True:
            db = SessionLocal()
            try:
                alerts = (db.execute(select(Alert).order_by(Alert.created_at.desc()).limit(5))
                          .scalars().all())
                incidents = (db.execute(select(CrashIncident).order_by(CrashIncident.updated_at.desc()).limit(5))
                             .scalars().all())
                telemetry_count = db.query(TelemetryEvent).count()
            finally:
                db.close()
            newest_alert = max((a.created_at for a in alerts), default=None)
            newest_incident = max((i.updated_at for i in incidents), default=None)
            payload = {
                "type": "snapshot",
                "telemetry_events_total": telemetry_count,
                "alerts": [alert_json(a) for a in alerts],
                "incidents": [{"id": i.id, "state": i.state, "lat": i.lat, "lng": i.lng,
                               "updated_at": ts(i.updated_at)} for i in incidents] if show_incidents else [],
                "new_alert": bool(newest_alert and newest_alert != last_alert_ts),
                "new_incident": bool(newest_incident and newest_incident != last_incident_ts),
            }
            last_alert_ts = newest_alert
            last_incident_ts = newest_incident
            await websocket.send_text(json.dumps(payload, default=str))
            await asyncio.sleep(2.0)
    except WebSocketDisconnect:
        return
    except Exception:
        try:
            await websocket.close(code=1011)
        except Exception:
            pass
