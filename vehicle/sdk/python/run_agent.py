#!/usr/bin/env python3
"""Run the RAKSHA-NET in-vehicle agent against a live backend.

This is the executable form of "install RAKSHA-NET into the upcoming cars": the
agent runs on the car's onboard compute, reads its own signals (GPS/IMU or
OBD-II/CAN), and streams privacy-safe telemetry to the control plane. It is
decision-support only — it never brakes, steers, or contacts emergency services.

Configure via environment (see vehicle_sdk/config.py), e.g.:

    export RAKSHA_BACKEND=https://control.example.org/api/v1
    export RAKSHA_TOKEN="$DEVICE_TOKEN"
    export RAKSHA_SENSOR_CODE=VEH-WB-001
    export RAKSHA_SIGNAL_SOURCE=obd_can        # or gps_imu | simulated
    export RAKSHA_TRANSPORT=https              # or mqtt
    python3 run_agent.py --iterations 600

With RAKSHA_SIGNAL_SOURCE=obd_can and a real calibration_ref, the agent emits
raw_source=real (audited to the attesting user). Without provenance it self-polices
down to estimated so the backend's 422 gate is never the only honesty guard.
"""
from __future__ import annotations

import argparse
import logging
import sys

sys.path.insert(0, ".")
from vehicle_sdk import VehicleAgent, load_config  # noqa: E402

log = logging.getLogger("rakshanet.ivu")


def main() -> int:
    ap = argparse.ArgumentParser(description="RAKSHA-NET in-vehicle agent")
    ap.add_argument("--iterations", type=int, default=60, help="samples to emit (0 = until stopped)")
    ap.add_argument("--rate-hz", type=float, default=None, help="override sample rate")
    ap.add_argument("--once", action="store_true", help="emit a single sample and exit")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    cfg = load_config()
    if args.rate_hz is not None:
        cfg.sample_rate_hz = args.rate_hz
    agent = VehicleAgent(cfg)
    log.info("agent up: sensor=%s source=%s transport=%s privacy=%s",
             cfg.sensor_code, cfg.signal_source, cfg.transport, cfg.privacy_mode)

    if args.once:
        p = agent.run_once()
        h = agent.health()
        log.info("sample: %s", p)
        log.info("health: %s", h)
        return 0

    try:
        agent.run(max_iterations=args.iterations or None)
    except KeyboardInterrupt:
        pass
    finally:
        flushed = agent.flush()
        log.info("stopped. queued=%d failed_publish=%d flushed=%d",
                 len(agent.queue), agent.failed_publish, flushed)
        log.info("health: %s", agent.health())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
