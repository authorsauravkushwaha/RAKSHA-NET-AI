"""VehicleAgent — the in-car loop that turns signals into attested telemetry.

Design mirrors the old roadside node's resilience (offline store-and-forward,
exponential back-off) but runs entirely in software on the vehicle. It never
touches identity: vehicle_track_id is an anonymous per-trip token, vehicle_id is
a hashed non-reversible token, and `privacy_mode` strips any identifiable field.

Scoped credentials use a per-session anonymous ID and omit position.

The agent is deliberately NOT an actuator: it is decision-support only. It does
not brake, steer, or contact emergency services. It reports.
"""
from __future__ import annotations

import logging
import math
import time
from collections import deque
from threading import Event
from datetime import datetime, timezone
from typing import Callable

from .config import VehicleConfig
from .protocol import VERSION, build_vehicle_telemetry, new_trip_id
from .signal_source import SignalSource, SignalUnavailable, SimulatedSource
from .transport import HttpsTransport, MqttTransport, Transport

log = logging.getLogger("rakshanet.ivu")


def _make_source(cfg: VehicleConfig) -> SignalSource:
    if cfg.signal_source == "simulated":
        return SimulatedSource(speed_limit_kmh=cfg.speed_limit_kmh)
    raise ValueError("A non-simulated source requires an OEM signal adapter")


def _make_transport(cfg: VehicleConfig) -> Transport:
    if cfg.transport == "mqtt":
        return MqttTransport(cfg.mqtt_host, cfg.mqtt_port, cfg.mqtt_topic_prefix, cfg.sensor_code, cfg.token)
    if cfg.transport != "https":
        raise ValueError("Unsupported telemetry transport")
    return HttpsTransport(cfg.backend_url, cfg.token, device_secret=cfg.device_secret)


class OfflineQueue:
    """Bounded in-memory store-and-forward (FIFO, oldest dropped when full)."""

    def __init__(self, capacity: int = 512):
        if capacity < 1:
            raise ValueError("Queue capacity must be positive")
        self._q: deque[dict] = deque()
        self._cap = capacity
        self.dropped = 0
        self.rejected = 0

    def push(self, payload: dict) -> None:
        if len(self._q) >= self._cap:
            self._q.popleft()
            self.dropped += 1
        self._q.append(payload)

    def drain(self, send: Callable[[dict], tuple[int, object]]) -> int:
        sent = 0
        for _ in range(min(len(self._q), 8)):
            p = self._q[0]
            code, _ = send(p)
            if 200 <= code < 300:
                self._q.popleft()
                sent += 1
            elif code in (400, 413, 422):
                self._q.popleft()
                self.rejected += 1
            else:
                break
        return sent

    def __len__(self) -> int:
        return len(self._q)


class VehicleAgent:
    def __init__(self, config: VehicleConfig | None = None, source: SignalSource | None = None,
                 transport: Transport | None = None):
        self.cfg = config or VehicleConfig()
        if self.cfg.device_secret and (self.cfg.token or self.cfg.transport != "https" or not self.cfg.privacy_mode):
            raise ValueError("Vehicle credentials require HTTPS transport, privacy mode, and no operator token")
        if self.cfg.signal_source not in {"simulated", "obd_can", "gps_imu"}:
            raise ValueError("Unsupported signal source")
        if self.cfg.signal_source != "simulated" and (source is None or isinstance(source, SimulatedSource)):
            raise ValueError("A non-simulated source requires an OEM signal adapter")
        if self.cfg.device_secret and self.cfg.signal_source != "simulated" and self.cfg.backend_url.split(":", 1)[0] != "https":
            raise ValueError("Non-simulated vehicle credentials require HTTPS")
        self.source = source or _make_source(self.cfg)
        self.transport = transport or _make_transport(self.cfg)
        self.queue = OfflineQueue()
        self.trip_id = new_trip_id()
        self.failed_publish = 0
        self.invalid_samples = 0
        self.unavailable_samples = 0
        self._source_unavailable = False
        self._retry_attempt = 0
        self._retry_at = 0.0
        self._stop = Event()

    # ---- per-sample conversion: car state -> attested telemetry event ----
    def step(self) -> dict | None:
        try:
            state = self.source.read()
        except SignalUnavailable:
            self.unavailable_samples += 1
            if not self._source_unavailable:
                log.warning("Vehicle signal provider unavailable; skipping observations")
            self._source_unavailable = True
            return None
        self._source_unavailable = False
        track = self.trip_id
        if self.cfg.signal_source == "simulated":
            raw_source = "simulated"
        elif (self.cfg.device_secret or self.cfg.signal_source == "gps_imu" or not state.observed_at
              or self.cfg.calibration_ref in ("", "CAL-UNSET")):
            raw_source = "estimated"
        else:
            raw_source = "real"

        observed = state.observed_at or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        try:
            if state.accel_g is not None and not math.isfinite(state.accel_g):
                raise ValueError("Non-finite acceleration")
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
                vehicle_id=track if self.cfg.device_secret else self.cfg.vehicle_id,
                trip_id=self.trip_id,
                accel_g=state.accel_g,
            )
        except (TypeError, ValueError):
            self.invalid_samples += 1
            log.warning("Dropped invalid vehicle sample")
            return None
        self.queue.push(payload)
        return payload

    def _send(self, payload: dict) -> tuple[int, object]:
        code, detail = self.transport.send(payload)
        if 200 <= code < 300:
            self._retry_attempt = 0
            self._retry_at = 0.0
        else:
            self.failed_publish += 1
            if code not in (400, 413, 422):
                self._retry_attempt += 1
                delay = 60.0 if code in (401, 403, 429) else backoff_ms(self._retry_attempt - 1) / 1000
                self._retry_at = time.monotonic() + delay
        return code, detail

    def flush(self) -> int:
        if time.monotonic() < self._retry_at:
            return 0
        return self.queue.drain(self._send)

    def run_once(self) -> dict | None:
        """Queue one observation, then attempt a bounded FIFO drain when due."""
        payload = self.step()
        self.flush()
        return payload

    def run(self, max_iterations: int | None = None) -> None:
        period = 1.0 / self.cfg.sample_rate_hz
        it = 0
        while not self._stop.is_set():
            self.run_once()
            it += 1
            if max_iterations is not None and it >= max_iterations:
                break
            self._stop.wait(period)

    def stop(self) -> None:
        self._stop.set()

    def health(self) -> dict:
        return {
            "sensor_code": self.cfg.sensor_code,
            "status": "degraded" if self._source_unavailable or self._retry_attempt or len(self.queue) else "online",
            "metrics": {
                "sensor_code": self.cfg.sensor_code,
                "queued": len(self.queue),
                "dropped": self.queue.dropped,
                "rejected": self.queue.rejected,
                "failed_publish": self.failed_publish,
                "invalid_samples": self.invalid_samples,
                "unavailable_samples": self.unavailable_samples,
                "sample_rate_hz": self.cfg.sample_rate_hz,
                "method": self.cfg.method,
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
