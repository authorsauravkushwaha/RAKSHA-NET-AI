#!/usr/bin/env python3
"""Run the RAKSHA-NET in-vehicle agent against a live backend.

This is the executable form of "install RAKSHA-NET into the upcoming cars": the
agent runs on the car's onboard compute, reads its own signals (GPS/IMU or
OBD-II/CAN), and streams privacy-safe telemetry to the control plane. It is
decision-support only — it never brakes, steers, or contacts emergency services.

Use a scoped device credential from enrollment. A non-simulated source also
requires a trusted OEM adapter installed with the service; see vehicle/spec.md.
"""
from __future__ import annotations

import argparse
import importlib
import os
import logging
import math
import signal

from vehicle_sdk import SignalSource, VehicleAgent, load_config  # noqa: E402

log = logging.getLogger("rakshanet.ivu")


def main() -> int:
    ap = argparse.ArgumentParser(description="RAKSHA-NET in-vehicle agent")
    ap.add_argument("--iterations", type=int, default=60, help="samples to emit (0 = until stopped)")
    ap.add_argument("--rate-hz", type=float, default=None, help="override sample rate")
    ap.add_argument("--once", action="store_true", help="emit a single sample and exit")
    ap.add_argument("--adapter", default=os.getenv("RAKSHA_SIGNAL_ADAPTER"),
                    help="trusted OEM factory as module:callable (returns a SignalSource)")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.iterations < 0:
        ap.error("--iterations cannot be negative")
    try:
        cfg = load_config()
        if args.rate_hz is not None:
            cfg.sample_rate_hz = args.rate_hz
        if not math.isfinite(cfg.sample_rate_hz) or not 0.01 <= cfg.sample_rate_hz <= 10:
            ap.error("Sample rate must be between 0.01 and 10 Hz")
        if not cfg.device_secret and not cfg.token:
            ap.error("Configure a vehicle credential")
        source = None
        if args.adapter:
            if cfg.signal_source == "simulated":
                ap.error("An OEM adapter requires a non-simulated RAKSHA_SIGNAL_SOURCE")
            module, sep, factory = args.adapter.partition(":")
            if not sep or not module or not factory.isidentifier():
                ap.error("--adapter must use module:callable syntax")
            source = getattr(importlib.import_module(module), factory)()
            if not isinstance(source, SignalSource):
                ap.error("OEM adapter factory must return a SignalSource instance")
        agent = VehicleAgent(cfg, source=source)
    except (ValueError, OSError, ImportError, AttributeError, TypeError) as exc:
        ap.error(str(exc))
    signal.signal(signal.SIGTERM, lambda *_: agent.stop())
    log.info("agent up: sensor=%s source=%s transport=%s privacy=%s",
             cfg.sensor_code, cfg.signal_source, cfg.transport, cfg.privacy_mode)

    if args.once:
        try:
            p = agent.run_once()
            log.info("health: %s", agent.health())
            return 0 if p is not None and not agent.queue and not agent.queue.rejected else 1
        finally:
            agent.source.close()

    try:
        agent.run(max_iterations=args.iterations or None)
    except KeyboardInterrupt:
        pass
    finally:
        flushed = agent.flush()
        log.info("stopped. queued=%d failed_publish=%d flushed=%d",
                 len(agent.queue), agent.failed_publish, flushed)
        agent.source.close()
        log.info("health: %s", agent.health())
    return 1 if agent.queue or agent.queue.rejected or agent.queue.dropped or agent.invalid_samples else 0


if __name__ == "__main__":
    raise SystemExit(main())
