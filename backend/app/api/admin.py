from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.config import get_settings
from app.core.country import get_country_profile
from app.core.database import get_db
from app.models import (Alert, AuditLog, CrashIncident, NearMissEvent, Sensor,
                        SystemHealth, TelemetryEvent)
from app.schemas import HealthProbe
from app.services import serialize

router = APIRouter(tags=["admin"])


def _check_database(db: Session) -> tuple[bool, str]:
    try:
        db.execute(text("SELECT 1"))
        return True, "connected"
    except Exception as exc:
        return False, str(exc)


@router.get("/health")
def health(db: Session = Depends(get_db)):
    """Unauthenticated liveness/readiness probe for orchestrators."""
    settings = get_settings()
    db_ok, db_detail = _check_database(db)
    payload = {
        "status": "ok" if db_ok else "degraded",
        "app": settings.app_name,
        "environment": settings.environment,
        "database": {"ok": db_ok, "detail": db_detail},
        "simulation_mode": True,  # demo deployment assumption; flip nothing until real infra exists
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    return payload


@router.get("/system/health")
def system_health(db: Session = Depends(get_db), user=Depends(require_permission("health:read"))):
    rows = db.query(SystemHealth).all()
    sensors_online = db.query(func.count(Sensor.id)).filter(Sensor.status == "online").scalar() or 0
    sensors_total = db.query(func.count(Sensor.id)).scalar() or 0
    db_ok, db_detail = _check_database(db)
    components = [{"component": "database", "status": "healthy" if db_ok else "down",
                   "details": {"detail": db_detail}},
                  {"component": "sensor-fleet", "status": "healthy" if sensors_online == sensors_total else ("degraded" if sensors_online else "down"),
                   "details": {"online": sensors_online, "total": sensors_total, "simulated": True}},
                  {"component": "risk-engine", "status": "healthy",
                   "details": {"version": "riskcast-baseline-2.0", "model": "rule-based, explainable"}},
                  {"component": "websocket", "status": "healthy", "details": {"path": "/api/v1/ws/monitoring"}},
                  {"component": "routing", "status": "healthy",
                   "details": {"provider": "osrm" if get_settings().osrm_url else "fallback-haversine (simulated estimates)"}}]
    return {"components": components,
            "stored_probes": [serialize.health(r) for r in rows],
            "recent_activity": {
                "telemetry_events": db.query(func.count(TelemetryEvent.id)).scalar() or 0,
                "real_telemetry_events": db.query(func.count(TelemetryEvent.id))
                    .filter(TelemetryEvent.raw_source == "real").scalar() or 0,
                "near_miss_events": db.query(func.count(NearMissEvent.id)).scalar() or 0,
                "incidents": db.query(func.count(CrashIncident.id)).scalar() or 0,
                "alerts": db.query(func.count(Alert.id)).scalar() or 0,
            }}


@router.post("/system/health", status_code=201)
def record_health(probe: HealthProbe, db: Session = Depends(get_db),
                  user=Depends(require_permission("health:read"))):
    existing = db.query(SystemHealth).filter_by(component=probe.component).first()
    if existing:
        existing.status = probe.status
        existing.details = json.dumps(probe.details)
        existing.checked_at = datetime.now(timezone.utc)
    else:
        existing = SystemHealth(component=probe.component, status=probe.status,
                                details=json.dumps(probe.details))
        db.add(existing)
    db.commit()
    return {"probe": serialize.health(existing)}


@router.get("/audit/logs")
def audit_logs(limit: int = 100, entity: str | None = None, db: Session = Depends(get_db),
               user=Depends(require_permission("audit:read"))):
    q = db.query(AuditLog)
    if entity:
        q = q.filter_by(entity=entity)
    rows = q.order_by(AuditLog.created_at.desc()).limit(min(limit, 500)).all()
    return {"logs": [serialize.audit_log(r) for r in rows]}


@router.get("/audit/verify")
def audit_verify(db: Session = Depends(get_db), user=Depends(require_permission("audit:read"))):
    """Recompute the audit hash chain and report the first broken link."""
    from app.services.audit import verify_chain
    return verify_chain(db)


@router.get("/settings/profile")
def settings_profile(user=Depends(require_permission("settings:read"))):
    settings = get_settings()
    profile = get_country_profile(settings.country_profile, settings.country_config_path or None)
    return {
        "country_profile": {
            "code": profile.code, "name": profile.name, "units": profile.units,
            "emergency_number": profile.emergency_number,
            "road_classifications": list(profile.road_classifications),
            "default_speed_limits_kmh": profile.default_speed_limits_kmh,
            "mapping_provider": profile.mapping_provider,
            "routing_provider": profile.routing_provider,
            "languages": list(profile.languages),
            "medical_facility_categories": list(profile.medical_facility_categories),
        },
        "risk_thresholds": {"moderate": settings.risk_threshold_moderate,
                            "high": settings.risk_threshold_high,
                            "critical": settings.risk_threshold_critical},
        "cors_origins": settings.cors_origin_list,
        "osrm_configured": bool(settings.osrm_url),
        "mqtt_configured": bool(settings.mqtt_host),
        "environment": settings.environment,
        "advisory_note": "Profiles are deployment-planning defaults, not legal advice. "
                         "Local regulation and validated datasets must govern any real deployment.",
    }
