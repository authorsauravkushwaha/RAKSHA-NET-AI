#!/usr/bin/env python3
"""Conformance checker — prove every language reference emits the same contract.

Reads newline-delimited JSON (optionally prefixed with "KIND ") from files or
stdin and validates each doc against vehicle/spec/vehicle-telemetry.schema.json's
*intent*: required keys, enums, ranges, and the provenance rules the backend
enforces (raw_source=real needs observed_at + meta.method + meta.calibration_ref).

Dependency-free (stdlib only) so it runs in CI and on a vehicle. Exit != 0 if any
doc is invalid.
"""
from __future__ import annotations

import json
import sys

ALLOWED_EVENT_TYPES = {
    "vehicle", "speeding", "braking", "harsh_braking",
    "obstacle", "weather", "impact", "near_miss", "hazard",
}
ALLOWED_METHODS = {
    "obd-can", "gps-imu", "gps-probe", "lidar",
    "radar-doppler", "loop", "video-homography",
}
ALLOWED_RAW = {"real", "simulated", "uploaded", "estimated"}
ALLOWED_VEHICLE_TYPES = {"car", "truck", "bus", "motorcycle", "auto", "bicycle", "unknown"}
PLATE_LIKE = __import__("re").compile(r"^[A-Z]{2}[ -]?\d{1,2}[ -]?[A-Z]{1,3}[ -]?\d{3,4}$", __import__("re").I)


def check_doc(doc: dict) -> list[str]:
    errs: list[str] = []
    if not isinstance(doc, dict):
        return ["not a JSON object"]
    for k in ("sensor_code", "event_type", "raw_source", "meta"):
        if k not in doc:
            errs.append(f"missing top-level key {k!r}")
    # observed_at OR clock_unsynced:true (the latter only for non-real sources)
    has_obs = bool(doc.get("observed_at"))
    has_unsynced = doc.get("clock_unsynced") is True
    if not has_obs and not has_unsynced:
        errs.append("missing observed_at (or clock_unsynced:true)")
    sc = doc.get("sensor_code", "")
    if not isinstance(sc, str) or len(sc) < 2:
        errs.append("sensor_code required (min 2 chars)")
    et = doc.get("event_type", "")
    if et not in ALLOWED_EVENT_TYPES:
        errs.append(f"event_type {et!r} invalid")
    rs = doc.get("raw_source", "")
    if rs not in ALLOWED_RAW:
        errs.append(f"raw_source {rs!r} invalid")
    if doc.get("vehicle_type", "unknown") not in ALLOWED_VEHICLE_TYPES:
        errs.append(f"vehicle_type {doc.get('vehicle_type')!r} invalid")
    meta = doc.get("meta") or {}
    if not isinstance(meta, dict):
        errs.append("meta must be an object")
    else:
        if "method" not in meta or "calibration_ref" not in meta or "source" not in meta:
            errs.append("meta must contain method, calibration_ref, source")
        if rs == "real":
            # real measurements must carry a producer timestamp; clock_unsynced is
            # not acceptable for attested field data.
            if not has_obs:
                errs.append("raw_source=real requires observed_at (clock_unsynced not allowed)")
            if meta.get("method") not in ALLOWED_METHODS:
                errs.append("raw_source=real requires valid meta.method")
            if not meta.get("calibration_ref"):
                errs.append("raw_source=real requires meta.calibration_ref")
    # ranges
    for name, lo, hi in (("speed_kmh", 0, 350), ("lat", -90, 90), ("lng", -180, 180), ("heading_deg", 0, 360)):
        v = doc.get(name)
        if v is not None and not (lo <= v <= hi):
            errs.append(f"{name} {v} out of range")
    track = doc.get("vehicle_track_id")
    if isinstance(track, str) and PLATE_LIKE.match(track):
        errs.append("vehicle_track_id looks like a number plate")
    return errs


def iter_docs(paths: list[str]):
    if not paths:
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            yield _parse(line)
        return
    for p in paths:
        with open(p, encoding="utf-8") as f:
            text = f.read().strip()
        if not text:
            continue
        # JSON array or newline-delimited objects
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                for d in parsed:
                    yield d
                continue
            yield parsed
            continue
        except json.JSONDecodeError:
            pass
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            yield _parse(line)


def _parse(line: str):
    # tolerate an optional "KIND " prefix (e.g. "VEHICLE {...}")
    if line and line[0].isalpha() and "{" in line:
        line = line[line.index("{"):]
    return json.loads(line)


def main() -> int:
    paths = sys.argv[1:]
    errors, count = [], 0
    for doc in iter_docs(paths):
        count += 1
        for e in check_doc(doc):
            errors.append(f"doc#{count}: {e}  -> {json.dumps(doc)[:120]}")
    for e in errors:
        print("CONFORMANCE FAIL:", e)
    print(f"validated {count} payload(s), {len(errors)} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
