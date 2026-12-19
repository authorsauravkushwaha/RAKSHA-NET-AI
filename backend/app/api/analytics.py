from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import cast, Date, func
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.models import (Ambulance, CrashIncident, EmergencyAssignment, IncidentEvidence,
                        NearMissEvent, RiskAssessment, RoadSegment, Alert, TelemetryEvent)
from app.services.cache import cache_get, cache_set

router = APIRouter(prefix="/analytics", tags=["analytics"])


def _days_ago(n: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=n)


@router.get("/provenance")
def provenance(days: int = 30, db: Session = Depends(get_db),
               user=Depends(require_permission("analytics:read"))):
    """Measured vs simulated split for every evidence table in the window.

    This is the honesty ledger: a deployment can only claim field results from
    the `real` / `uploaded` columns. Simulated rows never count towards them.
    """
    since = _days_ago(days)

    def split(model, col):
        rows = (db.query(col, func.count(model.id)).filter(model.created_at >= since)
                .group_by(col).all())
        counts = {(k or "unknown"): int(n) for k, n in rows}
        measured = counts.get("real", 0) + counts.get("uploaded", 0)
        return {"by_source": counts, "measured": measured,
                "simulated_or_estimated": sum(counts.values()) - measured}

    out = {
        "window_days": days,
        "telemetry": split(TelemetryEvent, TelemetryEvent.raw_source),
        "risk_assessments": split(RiskAssessment, RiskAssessment.data_source),
        "near_misses": split(NearMissEvent, NearMissEvent.sensor_source),
        "incidents": split(CrashIncident, CrashIncident.source),
    }
    out["field_data_present"] = any(v["measured"] > 0 for k, v in out.items() if isinstance(v, dict))
    out["note"] = ("Only 'real' and 'uploaded' rows are field measurements. Until field_data_present is true "
                   "every metric in this deployment describes the simulation, not a road.")
    return out


@router.get("/overview")
def overview(days: int = 30, db: Session = Depends(get_db),
             user=Depends(require_permission("analytics:read"))):
    cache_key = f"analytics:overview:{days}"
    cached = cache_get(cache_key)
    if cached is not None:
        cached["cached"] = True
        return cached
    since = _days_ago(days)
    segments = db.query(RoadSegment).count()
    # Latest assessment per segment in ONE query (greatest-n-per-group), not N+1.
    latest_q = (db.query(RiskAssessment.road_segment_id,
                         func.max(RiskAssessment.created_at).label("last_at"))
                .group_by(RiskAssessment.road_segment_id).subquery())
    latest_rows = (db.query(RiskAssessment.risk_score)
                   .join(latest_q, (RiskAssessment.road_segment_id == latest_q.c.road_segment_id)
                         & (RiskAssessment.created_at == latest_q.c.last_at))
                   .all())
    high_risk = sum(1 for (score,) in latest_rows if 51 <= score < 76)
    critical = sum(1 for (score,) in latest_rows if score >= 76)
    speed_events = (db.query(func.count(RiskAssessment.id))
                    .filter(RiskAssessment.created_at >= since, RiskAssessment.risk_score >= 51).scalar() or 0)
    near_misses = db.query(func.count(NearMissEvent.id)).filter(NearMissEvent.created_at >= since).scalar() or 0
    incidents = db.query(func.count(CrashIncident.id)).filter(CrashIncident.created_at >= since).scalar() or 0
    verified = db.query(func.count(CrashIncident.id)).filter(
        CrashIncident.created_at >= since,
        CrashIncident.state.in_(["VERIFIED", "DISPATCH_PENDING", "ACKNOWLEDGED", "RESPONDING", "RESOLVED"])).scalar() or 0
    false_alarms = db.query(func.count(CrashIncident.id)).filter(
        CrashIncident.created_at >= since, CrashIncident.state == "FALSE_ALARM").scalar() or 0
    ambulances_available = db.query(func.count(Ambulance.id)).filter(Ambulance.availability == "available").scalar() or 0
    emergency_alerts = db.query(func.count(Alert.id)).filter(
        Alert.created_at >= since, Alert.level.in_(["danger", "critical"])).scalar() or 0
    result = {
        "window_days": days,
        "monitored_segments": segments,
        "current_high_risk_segments": high_risk,
        "current_critical_segments": critical,
        "high_risk_assessments_window": speed_events,
        "near_misses_window": near_misses,
        "incidents_window": incidents,
        "incidents_verified_window": verified,
        "false_alarms_window": false_alarms,
        "ambulances_available": ambulances_available,
        "emergency_alerts_window": emergency_alerts,
        "measurement_note": "Counts above are measured from stored events (mostly simulated in demo). "
                            "No lives-saved or crash-reduction percentages are reported — see docs/limitations.",
    }
    cache_set(cache_key, result, ttl_seconds=15)
    result["cached"] = False
    return result


@router.get("/road-risk")
def road_risk(db: Session = Depends(get_db), user=Depends(require_permission("analytics:read"))):
    from app.services import serialize
    out = []
    for seg in db.query(RoadSegment).all():
        latest = (db.query(RiskAssessment).filter_by(road_segment_id=seg.id)
                  .order_by(RiskAssessment.created_at.desc()).first())
        assessments = (db.query(func.count(RiskAssessment.id)).filter_by(road_segment_id=seg.id).scalar() or 0)
        near = db.query(func.count(NearMissEvent.id)).filter_by(road_segment_id=seg.id).scalar() or 0
        out.append({"segment": serialize.road_segment(seg),
                    "latest_assessment": serialize.risk_assessment(latest) if latest else None,
                    "total_assessments": assessments, "near_misses": near})
    return {"segments": out}


def _daily_counts(model, date_col, days: int, db: Session, extra_filter=None):
    since = _days_ago(days)
    q = db.query(cast(date_col, Date).label("day"), func.count().label("count")).filter(date_col >= since)
    if extra_filter is not None:
        q = q.filter(extra_filter)
    rows = q.group_by("day").order_by("day").all()
    return [{"day": str(r.day), "count": r.count} for r in rows]


@router.get("/near-miss-trends")
def near_miss_trends(days: int = 30, db: Session = Depends(get_db),
                     user=Depends(require_permission("analytics:read"))):
    by_day = _daily_counts(NearMissEvent, NearMissEvent.created_at, days, db)
    by_type = dict(db.query(NearMissEvent.event_type, func.count())
                   .filter(NearMissEvent.created_at >= _days_ago(days))
                   .group_by(NearMissEvent.event_type).all())
    by_severity = dict(db.query(NearMissEvent.severity, func.count())
                       .filter(NearMissEvent.created_at >= _days_ago(days))
                       .group_by(NearMissEvent.severity).all())
    return {"window_days": days, "by_day": by_day, "by_type": by_type, "by_severity": by_severity}


@router.get("/incident-trends")
def incident_trends(days: int = 30, db: Session = Depends(get_db),
                    user=Depends(require_permission("analytics:read"))):
    by_day = _daily_counts(CrashIncident, CrashIncident.created_at, days, db)
    by_state = dict(db.query(CrashIncident.state, func.count())
                    .filter(CrashIncident.created_at >= _days_ago(days))
                    .group_by(CrashIncident.state).all())
    return {"window_days": days, "by_day": by_day, "by_state": by_state}


@router.get("/response-performance")
def response_performance(days: int = 90, db: Session = Depends(get_db),
                         user=Depends(require_permission("analytics:read"))):
    since = _days_ago(days)
    # Detection -> acknowledgement latency (simulated clock in demo; measured from stored timestamps)
    acked = db.query(CrashIncident).filter(
        CrashIncident.created_at >= since, CrashIncident.acknowledged_at.isnot(None)).all()
    ack_deltas = [(i.acknowledged_at.replace(tzinfo=timezone.utc) - i.created_at.replace(tzinfo=timezone.utc)).total_seconds() / 60 for i in acked]
    resolved = db.query(CrashIncident).filter(
        CrashIncident.created_at >= since, CrashIncident.resolved_at.isnot(None)).all()
    res_deltas = [(i.resolved_at.replace(tzinfo=timezone.utc) - i.created_at.replace(tzinfo=timezone.utc)).total_seconds() / 60 for i in resolved]
    assignments = db.query(EmergencyAssignment).filter(EmergencyAssignment.created_at >= since).all()
    live_routes = sum(1 for a in assignments if a.route_live)
    false_alarms = db.query(func.count(CrashIncident.id)).filter(
        CrashIncident.created_at >= since, CrashIncident.state == "FALSE_ALARM").scalar() or 0
    total_incidents = db.query(func.count(CrashIncident.id)).filter(CrashIncident.created_at >= since).scalar() or 0

    def _avg(xs):
        return round(sum(xs) / len(xs), 2) if xs else None

    return {
        "window_days": days,
        "avg_detection_to_ack_minutes": _avg(ack_deltas),
        "avg_detection_to_resolution_minutes": _avg(res_deltas),
        "assignments_total": len(assignments),
        "assignments_with_live_routes": live_routes,
        "routes_simulated": len(assignments) - live_routes,
        "false_alarms": false_alarms,
        "total_incidents": total_incidents,
        "false_alarm_rate": round(false_alarms / total_incidents, 3) if total_incidents else None,
        "measurement_note": "Latency figures are computed from stored timestamps. In the demo these derive from "
                            "simulated scenarios; they demonstrate the measurement pipeline, not real-world response times.",
    }


@router.get("/detection-quality")
def detection_quality(days: int = 30, db: Session = Depends(get_db),
                      user=Depends(require_permission("analytics:read"))):
    """Verification/evidence quality indicators (NOT measured false-alarm rates).

    The numbers here are *operational* proxies from this deployment's own
    decisions: how often humans rejected incidents, how much evidence was
    device-signed, and how many independent sources backed a verification. They
    cannot substitute for a field trial that measures false positives and false
    negatives against a ground-truth crash registry (audit item 55).
    """
    since = _days_ago(days)
    incidents = (db.query(CrashIncident.state, func.count(CrashIncident.id))
                 .filter(CrashIncident.created_at >= since).group_by(CrashIncident.state).all())
    states = {state: int(n) for state, n in incidents}
    closed = states.get("FALSE_ALARM", 0) + states.get("RESOLVED", 0)
    rejected_ratio = (states.get("FALSE_ALARM", 0) / closed) if closed else None

    nm_rows = (db.query(NearMissEvent.verification_status, func.count(NearMissEvent.id))
               .filter(NearMissEvent.created_at >= since)
               .group_by(NearMissEvent.verification_status).all())
    nm = {status: int(n) for status, n in nm_rows}
    nm_total = sum(nm.values())

    ev_rows = (db.query(IncidentEvidence.signature_valid, func.count(IncidentEvidence.id))
               .filter(IncidentEvidence.created_at >= since)
               .group_by(IncidentEvidence.signature_valid).all())
    ev = {("signed_ok" if k is True else "signed_invalid" if k is False else "unsigned"): int(n)
          for k, n in ev_rows}
    ev_total = sum(ev.values())

    return {
        "window_days": days,
        "incidents": {"by_state": states, "closed": closed,
                      "rejected_false_alarm_ratio": (round(rejected_ratio, 3)
                                                     if rejected_ratio is not None else None)},
        "near_misses": {"by_verification_status": nm, "total": nm_total,
                        "verified_ratio": round(nm.get("verified", 0) / nm_total, 3) if nm_total else None},
        "evidence_provenance": {"by_signature_status": ev, "total": ev_total,
                                "signed_ratio": round((ev.get("signed_ok", 0) / ev_total), 3) if ev_total else None},
        "caveat": ("These are process indicators from this deployment only. Real false-positive and "
                   "false-negative rates require an independently labelled crash registry and a "
                   "controlled field trial; no such measurement exists here."),
    }
