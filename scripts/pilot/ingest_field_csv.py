#!/usr/bin/env python3
"""Ingest calibrated field measurements into RAKSHA-NET as `raw_source=real`.

This is the ONLY supported path for turning a pilot's measurements into platform
data. It refuses rows that lack provenance, so nothing enters the `real` ledger
(GET /api/v1/analytics/provenance) by accident.

CSV columns (header required):
  observed_at        ISO-8601 UTC, e.g. 2026-12-18T08:15:04Z
  road_segment_code  existing segment code, e.g. WB-NH16-KM112-113
  sensor_code        registered sensor with is_simulated=false (checked server-side)
  vehicle_track_id   anonymous per-pass token; NEVER a number plate
  vehicle_type       car|truck|bus|motorcycle|auto|bicycle|unknown
  speed_kmh          measured speed (blank if not measured)
  heading_deg        optional
  lat, lng           optional
  event_type         vehicle|speeding|braking|harsh_braking|obstacle|weather|impact|near_miss|hazard
  method             radar-doppler|lidar|loop|video-homography|gps-probe|obd-can|gps-imu   (how speed was measured)
  calibration_ref    identifier of the calibration record (docs/pilot-protocol.md §3)

Usage:
  python scripts/pilot/ingest_field_csv.py measurements.csv \
      --api https://control.example.org/api/v1 --token "$RAKSHA_TOKEN" [--dry-run]
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

VEHICLE_TYPES = {"car", "truck", "bus", "motorcycle", "auto", "bicycle", "unknown"}
EVENT_TYPES = {"vehicle", "speeding", "braking", "harsh_braking", "obstacle",
               "weather", "impact", "near_miss", "hazard"}
METHODS = {"radar-doppler", "lidar", "loop", "video-homography", "gps-probe",
           "obd-can", "gps-imu"}
PLATE_LIKE = re.compile(r"^[A-Z]{2}[ -]?\d{1,2}[ -]?[A-Z]{1,3}[ -]?\d{3,4}$", re.I)  # Indian plate shape


class RowError(ValueError):
    pass


def parse_row(row: dict, line: int) -> dict:
    def need(k):
        v = (row.get(k) or "").strip()
        if not v:
            raise RowError(f"line {line}: missing {k}")
        return v

    try:
        ts = datetime.fromisoformat(need("observed_at").replace("Z", "+00:00"))
    except ValueError as exc:
        raise RowError(f"line {line}: bad observed_at ({exc})")
    if ts.tzinfo is None:
        raise RowError(f"line {line}: observed_at must carry a timezone (use Z)")
    if ts > datetime.now(timezone.utc):
        raise RowError(f"line {line}: observed_at is in the future")

    track = need("vehicle_track_id")
    if PLATE_LIKE.match(track):
        raise RowError(f"line {line}: vehicle_track_id looks like a number plate — use an anonymous token")

    vtype = need("vehicle_type").lower()
    if vtype not in VEHICLE_TYPES:
        raise RowError(f"line {line}: vehicle_type {vtype!r} not in {sorted(VEHICLE_TYPES)}")
    etype = (row.get("event_type") or "vehicle").strip().lower()
    if etype not in EVENT_TYPES:
        raise RowError(f"line {line}: event_type {etype!r} invalid")

    speed = (row.get("speed_kmh") or "").strip()
    out = {
        "sensor_code": need("sensor_code"),
        "road_segment_code": need("road_segment_code"),
        "vehicle_track_id": track,
        "vehicle_type": vtype,
        "event_type": etype,
        "raw_source": "real",
        "observed_at": ts.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "meta": {"method": need("method"), "calibration_ref": need("calibration_ref")},
    }
    if out["meta"]["method"] not in METHODS:
        raise RowError(f"line {line}: method {out['meta']['method']!r} not in {sorted(METHODS)}")
    if speed:
        try:
            out["speed_kmh"] = float(speed)
        except ValueError:
            raise RowError(f"line {line}: speed_kmh not numeric")
        if not 0 <= out["speed_kmh"] <= 350:
            raise RowError(f"line {line}: speed_kmh out of range")
    for k in ("heading_deg", "lat", "lng"):
        v = (row.get(k) or "").strip()
        if v:
            out[k] = float(v)
    return out


def post(api: str, token: str, body: dict) -> tuple[int, str]:
    req = urllib.request.Request(f"{api.rstrip('/')}/telemetry", method="POST",
                                 data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json",
                                          "Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, r.read().decode()[:200]
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()[:200]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv")
    ap.add_argument("--api", default="http://localhost:8000/api/v1")
    ap.add_argument("--token", default="")
    ap.add_argument("--dry-run", action="store_true", help="validate only; send nothing")
    a = ap.parse_args()

    rows, errors = [], []
    with open(a.csv, newline="", encoding="utf-8") as f:
        for i, row in enumerate(csv.DictReader(f), start=2):
            try:
                rows.append(parse_row(row, i))
            except RowError as exc:
                errors.append(str(exc))
    if errors:
        print(f"REFUSED: {len(errors)} invalid row(s); nothing was sent.", file=sys.stderr)
        for e in errors[:50]:
            print("  -", e, file=sys.stderr)
        return 2
    print(f"{len(rows)} row(s) valid.")
    if a.dry_run:
        return 0
    if not a.token:
        print("--token is required to send (role needs sensors:write)", file=sys.stderr)
        return 2
    sent = failed = 0
    for body in rows:
        status, text = post(a.api, a.token, body)
        if status == 201:
            sent += 1
        else:
            failed += 1
            print(f"  ! {status}: {text}", file=sys.stderr)
    print(f"sent={sent} failed={failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
