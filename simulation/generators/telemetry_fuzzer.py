#!/usr/bin/env python3
"""Generate synthetic telemetry as JSONL for offline replay/load testing. NOT real data."""
import argparse
import json
import math
import random
from datetime import datetime, timedelta, timezone

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--count", type=int, default=100)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--segment", default="WB-NH16-KM114-115")
    args = p.parse_args()
    rng = random.Random(args.seed)
    start = datetime.now(timezone.utc) - timedelta(minutes=args.count)
    for i in range(args.count):
        speed = max(0.0, rng.gauss(62, 14))
        event = {
            "sensor_code": "GW-WB-002",
            "vehicle_track_id": f"FUZZ-{rng.randint(1, 24):03d}",
            "vehicle_type": rng.choice(["car", "car", "car", "truck", "bus", "motorcycle"]),
            "speed_kmh": round(speed, 1),
            "heading_deg": round(58 + rng.gauss(0, 4), 1),
            "lat": round(22.3455 + i * 0.00001 + rng.gauss(0, 0.00002), 6),
            "lng": round(87.3340 + i * 0.000013 + rng.gauss(0, 0.00002), 6),
            "event_type": "speeding" if speed > 80 else "vehicle",
            "raw_source": "simulated",
            "observed_at": (start + timedelta(seconds=i * 3)).isoformat(),
        }
        print(json.dumps(event))

if __name__ == "__main__":
    main()
