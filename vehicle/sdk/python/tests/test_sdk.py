"""Unit tests for the in-vehicle Python SDK. No network, no hardware."""
from __future__ import annotations

import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SDK = os.path.join(HERE, "..")
sys.path.insert(0, SDK)

from vehicle_sdk import (  # noqa: E402
    VERSION, VehicleConfig, VehicleAgent, SimulatedSource,
    build_vehicle_telemetry, validate_vehicle_telemetry, to_json,
    OfflineQueue, ALLOWED_EVENT_TYPES,
)
from vehicle_sdk.transport import Transport  # noqa: E402


class FakeTransport(Transport):
    def __init__(self, fail_until: int = 0):
        self.sent = []
        self.health = []
        self._calls = 0
        self.fail_until = fail_until

    def send(self, payload):
        self._calls += 1
        if self._calls <= self.fail_until:
            return 500, {"error": "down"}
        self.sent.append(payload)
        return 201, {"id": "x"}

    def send_health(self, payload):
        self.health.append(payload)
        return 200, {}


def test_protocol_rejects_plate_like_track_id():
    with pytest.raises(ValueError):
        build_vehicle_telemetry(
            sensor_code="VEH-01", vehicle_track_id="WB12AB1234",
            event_type="vehicle", raw_source="simulated",
            method="obd-can", calibration_ref="CAL-1",
        )


def test_protocol_real_requires_provenance():
    with pytest.raises(ValueError):
        build_vehicle_telemetry(
            sensor_code="VEH-01", vehicle_track_id="tok-1",
            event_type="vehicle", raw_source="real",
            observed_at=None, method="obd-can", calibration_ref="CAL-1",
        )
    # with provenance it builds
    doc = build_vehicle_telemetry(
        sensor_code="VEH-01", vehicle_track_id="tok-1",
        event_type="vehicle", raw_source="real",
        observed_at="2026-12-18T08:15:04Z", method="obd-can",
        calibration_ref="CAL-2026-12-001", speed_kmh=64.3, accel_g=-0.3,
    )
    assert doc["meta"]["source"] == "in-vehicle-sdk"
    assert doc["meta"]["accel_g"] == -0.3
    assert doc["raw_source"] == "real"


def test_protocol_invalid_event_type():
    with pytest.raises(ValueError):
        build_vehicle_telemetry(
            sensor_code="VEH-01", vehicle_track_id="tok-1",
            event_type="not_a_type", raw_source="simulated",
            method="obd-can", calibration_ref="CAL-1",
        )


def test_validate_vehicle_telemetry_on_parsed_doc():
    doc = build_vehicle_telemetry(
        sensor_code="VEH-01", vehicle_track_id="tok-1", event_type="speeding",
        raw_source="real", observed_at="2026-12-18T08:15:04Z",
        method="obd-can", calibration_ref="CAL-2026-12-001", speed_kmh=95.0,
    )
    assert validate_vehicle_telemetry(doc) == []
    doc["raw_source"] = "real"
    doc.pop("observed_at", None)
    assert validate_vehicle_telemetry(doc)  # now missing observed_at -> errors


def test_agent_run_once_ingests_and_flushes():
    cfg = VehicleConfig(sensor_code="VEH-TEST", signal_source="simulated",
                        calibration_ref="CAL-2026-12-001", method="obd-can")
    agent = VehicleAgent(config=cfg, transport=FakeTransport())
    p = agent.run_once()
    assert p is not None
    assert agent.transport.sent  # accepted by backend-shaped fake
    assert p["event_type"] in ALLOWED_EVENT_TYPES


def test_agent_offline_store_and_forward():
    cfg = VehicleConfig(sensor_code="VEH-TEST", signal_source="simulated",
                        calibration_ref="CAL-2026-12-001")
    # transport fails the first 6 sends (3 run_once cycles issue 1+2+3 = 6 sends),
    # then accepts — exercising store-and-forward buffering, then drain.
    fake = FakeTransport(fail_until=6)
    agent = VehicleAgent(config=cfg, transport=fake)
    for _ in range(3):
        agent.run_once()
    assert len(agent.queue) == 3          # buffered while backend is down
    agent.run_once()                       # 4th cycle: transport up -> flush drains
    assert len(agent.queue) == 0
    assert len(fake.sent) == 4


def test_offline_queue_drops_oldest_when_full():
    q = OfflineQueue(capacity=2)
    q.push({"i": 1}); q.push({"i": 2}); q.push({"i": 3})
    assert len(q) == 2
    assert q.dropped == 1
    assert q._q[0]["i"] == 2


def test_privacy_mode_strips_location():
    cfg = VehicleConfig(signal_source="simulated", privacy_mode=True,
                        sensor_code="VEH-PRIV", calibration_ref="CAL-1")
    agent = VehicleAgent(config=cfg, transport=FakeTransport())
    p = agent.run_once()
    assert p["lat"] is None and p["lng"] is None


def test_sdk_emits_spec_shaped_json():
    doc = build_vehicle_telemetry(
        sensor_code="VEH-01", vehicle_track_id="tok-1", event_type="vehicle",
        raw_source="real", observed_at="2026-12-18T08:15:04Z",
        method="obd-can", calibration_ref="CAL-2026-12-001",
    )
    s = to_json(doc)
    parsed = json.loads(s)
    assert set(parsed) >= {"sensor_code", "event_type", "raw_source", "observed_at", "meta"}
    assert parsed["meta"]["method"] == "obd-can"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
