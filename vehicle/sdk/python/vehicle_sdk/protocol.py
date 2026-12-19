"""Payload construction + validation for vehicle telemetry.

Mirrors the language-agnostic contract in vehicle/spec/vehicle-telemetry.schema.json
and the backend's provenance rules (POST /api/v1/telemetry). The C and TypeScript
references emit the same shape; vehicle/conformance/check.py verifies all three agree.
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any

VERSION = "vehicle-sdk/1.0.0"

ALLOWED_EVENT_TYPES = {
    "vehicle", "speeding", "braking", "harsh_braking",
    "obstacle", "weather", "impact", "near_miss", "hazard",
}
ALLOWED_METHODS = {
    "obd-can", "gps-imu", "gps-probe", "lidar",
    "radar-doppler", "loop", "video-homography",
}
PLATE_LIKE = re.compile(r"^[A-Z]{2}[ -]?\d{1,2}[ -]?[A-Z]{1,3}[ -]?\d{3,4}$", re.I)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def build_vehicle_telemetry(
    *,
    sensor_code: str,
    vehicle_track_id: str | None,
    event_type: str,
    raw_source: str,
    observed_at: str | None = None,
    speed_kmh: float | None = None,
    heading_deg: float | None = None,
    lat: float | None = None,
    lng: float | None = None,
    vehicle_type: str = "car",
    method: str = "obd-can",
    calibration_ref: str = "",
    vehicle_id: str = "veh-anon",
    trip_id: str | None = None,
    accel_g: float | None = None,
    extra_meta: dict[str, Any] | None = None,
) -> dict:
    """Build one telemetry event. Raises ValueError on contract/provenance violations."""
    errors = validate_fields(
        sensor_code=sensor_code, event_type=event_type, raw_source=raw_source,
        observed_at=observed_at, speed_kmh=speed_kmh, vehicle_type=vehicle_type,
        method=method, calibration_ref=calibration_ref,
        vehicle_track_id=vehicle_track_id, lat=lat, lng=lng, heading_deg=heading_deg,
    )
    if errors:
        raise ValueError("; ".join(errors))

    meta: dict[str, Any] = {
        "method": method,
        "calibration_ref": calibration_ref,
        "vehicle_id": vehicle_id,
        "source": "in-vehicle-sdk",
    }
    if trip_id:
        meta["trip_id"] = trip_id
    if accel_g is not None:
        meta["accel_g"] = round(float(accel_g), 3)
    if extra_meta:
        meta.update(extra_meta)

    return {
        "sensor_code": sensor_code,
        "vehicle_track_id": vehicle_track_id,
        "vehicle_type": vehicle_type,
        "speed_kmh": None if speed_kmh is None else round(float(speed_kmh), 1),
        "heading_deg": heading_deg,
        "lat": lat,
        "lng": lng,
        "event_type": event_type,
        "raw_source": raw_source,
        "observed_at": observed_at or _now_iso(),
        "meta": meta,
    }


def validate_fields(
    *,
    sensor_code: str,
    event_type: str,
    raw_source: str,
    observed_at: str | None,
    speed_kmh: float | None,
    vehicle_type: str,
    method: str,
    calibration_ref: str,
    vehicle_track_id: str | None,
    lat: float | None = None,
    lng: float | None = None,
    heading_deg: float | None = None,
) -> list[str]:
    errors: list[str] = []
    if not sensor_code or len(sensor_code) < 2:
        errors.append("sensor_code required (min 2 chars)")
    if event_type not in ALLOWED_EVENT_TYPES:
        errors.append(f"event_type {event_type!r} not in {sorted(ALLOWED_EVENT_TYPES)}")
    if raw_source not in ("real", "simulated", "uploaded", "estimated"):
        errors.append(f"raw_source {raw_source!r} invalid")
    if raw_source == "real":
        if not observed_at:
            errors.append("raw_source=real requires observed_at (producer timestamp)")
        if not method or method not in ALLOWED_METHODS:
            errors.append("raw_source=real requires a valid meta.method")
        if not calibration_ref:
            errors.append("raw_source=real requires meta.calibration_ref")
    if speed_kmh is not None and not (0 <= speed_kmh <= 350):
        errors.append("speed_kmh out of range [0,350]")
    if vehicle_type not in ("car", "truck", "bus", "motorcycle", "auto", "bicycle", "unknown"):
        errors.append(f"vehicle_type {vehicle_type!r} invalid")
    if vehicle_track_id and PLATE_LIKE.match(vehicle_track_id):
        errors.append("vehicle_track_id looks like a number plate — use an anonymous token")
    for name, val, lo, hi in (("lat", lat, -90, 90), ("lng", lng, -180, 180),
                              ("heading_deg", heading_deg, 0, 360)):
        if val is not None and not (lo <= val <= hi):
            errors.append(f"{name} out of range")
    return errors


def validate_vehicle_telemetry(doc: dict) -> list[str]:
    """Validate a parsed payload dict (e.g. from another language's output)."""
    return validate_fields(
        sensor_code=doc.get("sensor_code", ""),
        event_type=doc.get("event_type", ""),
        raw_source=doc.get("raw_source", ""),
        observed_at=doc.get("observed_at"),
        speed_kmh=doc.get("speed_kmh"),
        vehicle_type=doc.get("vehicle_type", "unknown"),
        method=(doc.get("meta") or {}).get("method", ""),
        calibration_ref=(doc.get("meta") or {}).get("calibration_ref", ""),
        vehicle_track_id=doc.get("vehicle_track_id"),
        lat=doc.get("lat"),
        lng=doc.get("lng"),
        heading_deg=doc.get("heading_deg"),
    )


def to_json(doc: dict) -> str:
    return json.dumps(doc, separators=(",", ":"), ensure_ascii=False)


def new_trip_id() -> str:
    return uuid.uuid4().hex[:16]
