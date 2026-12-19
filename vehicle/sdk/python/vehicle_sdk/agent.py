"""VehicleAgent — the in-car loop that turns signals into attested telemetry.

Design mirrors the old roadside node's resilience (offline store-and-forward,
exponential back-off) but runs entirely in software on the vehicle. It never
touches identity: vehicle_track_id is an anonymous per-trip token, vehicle_id is
a hashed non-reversible token, and `privacy_mode` strips any identifiable field.

The agent is deliberately NOT an actuator: it is decision-support only. It does
not brake, steer, or contact emergency services. It reports.
"""
from __future__ import annotations

import logging
import math
import time
from datetime import datetime, timezone
from typing import Callable

from .config import VehicleConfig
from .protocol import (
    VERSION, build_vehicle_telemetry, new_trip_id, validate_vehicle_telemetry,
)
from .signal_source import SignalSource, SimulatedSource
from .transport import HttpsTransport, MqttTransport, Transport

log = logging.getLogger("rakshanet.ivu")


def _make_source(cfg: VehicleConfig) -> SignalSource:
    if cfg.signal_source == "simulated":
        return SimulatedSource(speed_limit_kmh=cfg.speed_limit_kmh)
    if cfg.signal_source == "gps_imu":
        from .signal_source import GpsImuSource
        return GpsImuSource()
    if cfg.signal_source == "obd_can":
        from .signal_source import ObdCanSource
        return ObdCanSource()
    return SimulatedSource(speed_limit_kmh=cfg.speed_limit_kmh)


def _make_transport(cfg: VehicleConfig) -> Transport:
    if cfg.transport == "mqtt":
        return MqttTransport(cfg.mqtt_host, cfg.mqtt_port, cfg.mqtt_topic_prefix, cfg.sensor_code, cfg.token)
    return HttpsTransport(cfg.backend_url, cfg.token)


class OfflineQueue:
    """Bounded in-memory store-and-forward (FIFO, oldest dropped when full)."""

    def __init__(self, capacity: int = 512):
        self._q: list[dict] = []
        self._cap = capacity
        self.dropped = 0

    def push(self, payload: dict) -> None:
        if len(self._q) >= self._cap:
            self._q.pop(0)
            self.dropped += 1
        self._q.append(payload)

    def drain(self, send: Callable[[dict], tuple[int, object]]) -> int:
        sent = 0
        while self._q:
            p = self._q[0]
            code, _ = send(p)
            if code in (200, 201, 0):  # 0 == queued-at-broker for MQTT
                self._q.pop(0)
                sent += 1
            else:
                break
        return sent

    def __len__(self) -> int:
        return len(self._q)


class VehicleAgent:
    def __init__(self, config: VehicleConfig | None = None, source: SignalSource | None = None,
                 transport: Transport | None = None):
        self.cfg = config or VehicleConfig()
        self.source = source or _make_source(self.cfg)
        self.transport = transport or _make_transport(self.cfg)
        self.queue = OfflineQueue()
        self.trip_id = new_trip_id()
        self.attempts = 0
        self.failed_publish = 0
        self._running = False

    # ---- per-sample conversion: car state -> attested telemetry event ----
    def step(self) -> dict | None:
        state = self.source.read()
        if self.cfg.privacy_mode:
            # never emit a stable trackable id per sample; rotate per trip only
            track = self.trip_id
        else:
            track = self.trip_id

        # Map raw_source: OBD/CAN with a calibration record is 'real';
        # simulated source is 'simulated'; uncalibrated GNSS is 'estimated'.
        if self.cfg.signal_source == "simulated":
            raw_source = "simulated"
        elif self.cfg.signal_source == "gps_imu":
            raw_source = "estimated"
        else:
            raw_source = "real" if self.cfg.calibration_ref and self.cfg.calibration_ref != "CAL-UNSET" else "estimated"

        # If the agent claims 'real' but lacks provenance, downgrade so the
        # backend's 422 gate is never the one enforcing honesty — we self-police.
        if raw_source == "real" and not (self.cfg.calibration_ref and self.cfg.calibration_ref != "CAL-UNSET"):
            raw_source = "estimated"

        observed = state.observed_at or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        try:
            payload = build_vehicle_telemetry(
                sensor_code=self.cfg.sensor_code,
                vehicle_track_id=track,
                event_type=state.event_type,
                raw_source=raw_source,
                observed_at=observed,
                speed_kmh=state.speed_kmh,
                heading_deg=state.heading_deg,
                lat=state.lat if not self.cfg.privacy_mode else None,
                lng=state.lng if not self.cfg.privacy_mode else None,
                vehicle_type=self.cfg.vehicle_type,
                method=self.cfg.method,
                calibration_ref=self.cfg.calibration_ref,
                vehicle_id=self.cfg.vehicle_id,
                trip_id=self.trip_id,
                accel_g=state.accel_g,
            )
        except ValueError as exc:
            log.warning("dropped invalid sample: %s", exc)
            return None

        code, _ = self.transport.send(payload)
        if code in (200, 201, 0):
            return payload
        # offline -> store and forward
        self.failed_publish += 1
        self.queue.push(payload)
        return payload

    def flush(self) -> int:
        if not self.queue:
            return 0
        return self.queue.drain(self.transport.send)

    def run_once(self) -> dict | None:
        """One sample + a flush. Used by tests and single-shot invocations."""
        p = self.step()
        self.flush()
        return p

    def run(self, max_iterations: int | None = None) -> None:
        """Blocking loop. `max_iterations` bounds it for tests/demos."""
        self._running = True
        it = 0
        period = 1.0 / max(self.cfg.sample_rate_hz, 0.01)
        try:
            while self._running:
                self.run_once()
                it += 1
                if max_iterations is not None and it >= max_iterations:
                    break
                time.sleep(period)
        finally:
            self._running = False

    def stop(self) -> None:
        self._running = False

    def health(self) -> dict:
        return {
            "sensor_code": self.cfg.sensor_code,
            "status": "degraded" if self.failed_publish > 5 or len(self.queue) > 50 else "online",
            "metrics": {
                "queued": len(self.queue),
                "failed_publish": self.failed_publish,
                "sample_rate_hz": self.cfg.sample_rate_hz,
                "raw_source_default": self.cfg.method,
                "privacy_mode": self.cfg.privacy_mode,
            },
            "firmware": VERSION,
            "observed_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }


def backoff_ms(attempt: int) -> int:
    if attempt <= 0:
        return 1000
    if attempt >= 6:
        return 60000
    return 1000 * (2 ** attempt)
