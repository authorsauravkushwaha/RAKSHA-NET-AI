"""Hotspot aggregation (single implementation used by the API and the simulator).

The hotspot is always *derived* from the verified events in a rolling window and
a ~250 m spatial cell — never incremented blindly. This keeps counts, dominance,
decay and exposure-normalised rates consistent across code paths.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import NearMissEvent, RiskHotspot
from app.services.near_miss import aggregate_hotspot, cell_key, hotspot_recommendation

HOTSPOT_WINDOW_DAYS = 30


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def refresh_hotspot(db: Session, segment_id: str, lat: float, lng: float,
                    exposure_passes: int | None = None,
                    now: datetime | None = None) -> RiskHotspot:
    """Recompute the hotspot for the cell containing (lat, lng)."""
    now = _aware(now) or datetime.now(timezone.utc)
    window_start = now - timedelta(days=HOTSPOT_WINDOW_DAYS)
    key = cell_key(lat, lng)

    rows = (db.query(NearMissEvent)
            .filter(NearMissEvent.road_segment_id == segment_id,
                    NearMissEvent.created_at >= window_start)
            .all())
    events = [{"event_type": e.event_type, "severity": e.severity,
               "occurred_at": _aware(e.observed_at) or _aware(e.created_at),
               "verification_status": e.verification_status}
              for e in rows if cell_key(e.lat, e.lng) == key]

    hotspot = db.query(RiskHotspot).filter_by(road_segment_id=segment_id, cell_key=key).first()
    if hotspot is None:
        hotspot = RiskHotspot(road_segment_id=segment_id, lat=lat, lng=lng, cell_key=key,
                              near_miss_count=0, severity_weight=0.0,
                              event_type_counts="{}", window_days=HOTSPOT_WINDOW_DAYS,
                              window_start=window_start)
        db.add(hotspot)
        db.flush()

    if exposure_passes is not None:
        hotspot.exposure_passes = int(exposure_passes)

    summary = aggregate_hotspot(events, exposure_passes=hotspot.exposure_passes or 0,
                                now=now, window_days=HOTSPOT_WINDOW_DAYS)
    hotspot.near_miss_count = summary["verified_events"]
    hotspot.severity_weight = summary["decayed_weight"]
    hotspot.dominant_event_type = summary["dominant_event_type"]
    hotspot.event_type_counts = json.dumps(summary["event_type_counts"])
    hotspot.last_event_at = now
    hotspot.updated_at = now
    hotspot.window_start = window_start
    hotspot.window_days = HOTSPOT_WINDOW_DAYS
    hotspot.recommendation = hotspot_recommendation(hotspot.near_miss_count,
                                                    hotspot.dominant_event_type)
    return hotspot
