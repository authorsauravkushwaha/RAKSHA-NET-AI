#!/usr/bin/env python3
"""Emit sample in-vehicle telemetry payloads (one JSON per line) for the
conformance checker. Mirrors what VehicleAgent produces at runtime.

    python emit_samples.py 3 > /tmp/py_payloads.jsonl
"""
from __future__ import annotations

import sys

from vehicle_sdk import build_vehicle_telemetry, to_json


def main() -> int:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    now = "2026-12-18T08:15:04Z"
    samples = [
        dict(sensor_code="VEH-PY-001", vehicle_track_id="trip-py-a", event_type="speeding",
             raw_source="real", observed_at=now, speed_kmh=92.0, heading_deg=90.0,
             lat=None, lng=None, vehicle_type="car", method="obd-can",
             calibration_ref="CAL-2026-12-001", vehicle_id="veh-anon-py",
             trip_id="trip-py-a", accel_g=-0.3),
        dict(sensor_code="VEH-PY-002", vehicle_track_id="trip-py-b", event_type="vehicle",
             raw_source="estimated", observed_at=None, speed_kmh=None, heading_deg=None,
             lat=22.3358, lng=87.3239, vehicle_type="truck", method="gps-imu",
             calibration_ref="CAL-X", vehicle_id="veh-anon-py2", trip_id=None, accel_g=None),
    ]
    for i in range(n):
        s = samples[i % len(samples)]
        print(to_json(build_vehicle_telemetry(**s)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
