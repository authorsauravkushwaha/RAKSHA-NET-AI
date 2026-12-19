#!/usr/bin/env python3
"""Repeatable telemetry-scale benchmark (audit item 90).

Writes N telemetry rows and times the window queries the API actually runs, so
"we never tested a million rows" becomes a measurement instead of an unknown.

Usage (use a scratch database!):
    DATABASE_URL=sqlite:////tmp/bench.db python scripts/bench/telemetry_scale.py --rows 200000
    DATABASE_URL=postgresql+psycopg://... python scripts/bench/telemetry_scale.py --rows 1000000

Report the output in docs/ — do not claim scale without a run.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend"))

os.environ.setdefault("ENVIRONMENT", "benchmark")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=100_000)
    ap.add_argument("--batch", type=int, default=5000)
    args = ap.parse_args()

    from app.core.database import Base, SessionLocal, engine
    from app.models import RoadSegment, TelemetryEvent

    Base.metadata.create_all(engine)
    db = SessionLocal()
    seg = RoadSegment(code="BENCH-SEG", name="Benchmark corridor", start_lat=22.3,
                      start_lng=87.3, end_lat=22.4, end_lng=87.4, length_km=12.0)
    existing = db.query(RoadSegment).filter_by(code=seg.code).first()
    seg = existing or seg
    if not existing:
        db.add(seg)
        db.commit()

    now = datetime.now(timezone.utc)
    start = time.perf_counter()
    written = 0
    while written < args.rows:
        chunk = min(args.batch, args.rows - written)
        db.bulk_save_objects([
            TelemetryEvent(road_segment_id=seg.id, vehicle_track_id=f"BENCH-{written + i}",
                           vehicle_type="car", speed_kmh=40 + (i % 60), event_type="vehicle",
                           raw_source="simulated",
                           observed_at=now - timedelta(seconds=(written + i) % 86400))
            for i in range(chunk)
        ])
        db.commit()
        written += chunk
        print(f"  inserted {written}/{args.rows}", end="\r", flush=True)
    insert_s = time.perf_counter() - start

    since = now - timedelta(hours=1)
    t0 = time.perf_counter()
    recent = (db.query(TelemetryEvent)
              .filter(TelemetryEvent.road_segment_id == seg.id,
                      TelemetryEvent.observed_at >= since).count())
    window_s = time.perf_counter() - t0

    t0 = time.perf_counter()
    _ = (db.query(TelemetryEvent).order_by(TelemetryEvent.created_at.desc()).limit(500).all())
    latest_s = time.perf_counter() - t0

    total = db.query(TelemetryEvent).count()
    print()
    print(f"rows={total} insert_s={insert_s:.1f} window_query_s={window_s:.3f} "
          f"latest_s={latest_s:.3f} recent_rows={recent}")
    print("Record this line in backend/performance.md with the database engine and hardware.")


if __name__ == "__main__":
    main()
