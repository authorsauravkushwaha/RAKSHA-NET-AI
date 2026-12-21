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


def test_agent_offline_store_and_forward(monkeypatch):
    from vehicle_sdk import agent as agent_module

    cfg = VehicleConfig(sensor_code="VEH-TEST", signal_source="simulated")
    fake = FakeTransport(fail_until=1)
    agent = VehicleAgent(config=cfg, transport=fake)
    now = [10.0]
    monkeypatch.setattr(agent_module.time, "monotonic", lambda: now[0])
    first = agent.run_once()
    second = agent.run_once()
    assert fake._calls == 1
    assert len(agent.queue) == 2
    now[0] = 11.0
    assert agent.flush() == 2
    assert len(agent.queue) == 0
    assert fake.sent == [first, second]


def test_network_failure_never_removes_pending_observation():
    q = OfflineQueue()
    q.push({"i": 1})
    assert q.drain(lambda _: (0, None)) == 0
    assert len(q) == 1
    assert q.drain(lambda _: (201, None)) == 1
    assert len(q) == 0


def test_rejected_observation_does_not_block_queue():
    q = OfflineQueue()
    q.push({"i": 1})
    q.push({"i": 2})
    assert q.drain(lambda doc: (422 if doc["i"] == 1 else 201, None)) == 1
    assert len(q) == 0
    assert q.rejected == 1


def test_vehicle_secret_requires_secure_transport_and_privacy():
    from vehicle_sdk import HttpsTransport

    with pytest.raises(ValueError, match="HTTPS"):
        HttpsTransport("http://example.test/api/v1", "", device_secret="secret")
    with pytest.raises(ValueError, match="privacy"):
        VehicleAgent(VehicleConfig(device_secret="secret", privacy_mode=False))
    with pytest.raises(ValueError, match="OEM signal adapter"):
        VehicleAgent(VehicleConfig(signal_source="obd_can"))
    with pytest.raises(ValueError, match="Unsupported signal source"):
        VehicleAgent(VehicleConfig(signal_source="unexpected"))


def test_credential_uses_device_header_and_refuses_redirect(monkeypatch):
    import io
    import urllib.error
    from vehicle_sdk import HttpsTransport

    transport = HttpsTransport("https://example.test/api/v1", "", device_secret="test-credential")

    def deny(req, timeout):
        assert req.get_header("X-device-secret") == "test-credential"
        assert req.get_header("Authorization") is None
        raise urllib.error.HTTPError(req.full_url, 307, "redirect", {"Location": "https://other.test"}, io.BytesIO())

    monkeypatch.setattr(transport.opener, "open", deny)
    assert transport.send({"speed_kmh": 10})[0] == 307
    handler = next(item for item in transport.opener.handlers if hasattr(item, "redirect_request"))
    assert handler.redirect_request(None, None, 307, "redirect", {}, "https://other.test") is None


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


def test_non_simulated_scoped_adapter_stays_estimated_and_private():
    from vehicle_sdk import ObdCanSource, VehicleState

    source = ObdCanSource(lambda: VehicleState(speed_kmh=23, lat=22, lng=87,
                                              observed_at="2026-12-18T08:15:04Z"))
    cfg = VehicleConfig(signal_source="obd_can", device_secret="test-secret",
                        backend_url="https://example.test/api/v1", calibration_ref="CAL-1")
    agent = VehicleAgent(cfg, source=source, transport=FakeTransport())
    payload = agent.run_once()
    assert payload["raw_source"] == "estimated"
    assert payload["lat"] is None and payload["lng"] is None
    assert payload["meta"]["vehicle_id"] == payload["vehicle_track_id"]
    assert "test-secret" not in repr(cfg)


def test_credential_can_be_loaded_from_a_file(tmp_path, monkeypatch):
    path = tmp_path / "credential"
    path.write_text("test-secret\n")
    monkeypatch.delenv("RAKSHA_DEVICE_SECRET", raising=False)
    monkeypatch.setenv("RAKSHA_DEVICE_SECRET_FILE", str(path))
    assert VehicleConfig.from_env().device_secret == "test-secret"
    monkeypatch.setenv("RAKSHA_DEVICE_SECRET", "ambiguous")
    with pytest.raises(ValueError, match="not both"):
        VehicleConfig.from_env()
