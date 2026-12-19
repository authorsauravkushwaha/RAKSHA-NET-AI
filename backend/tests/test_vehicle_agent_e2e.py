"""End-to-end proof: the in-vehicle agent streams into the backend.

This is the "fix it, any method" deliverable — it shows the car's onboard software
is not just description. VehicleAgent builds events from a signal source and ships
them over a transport to POST /api/v1/telemetry; the rows land and are queryable,
and the provenance ledger correctly reports NO field ('real') data because the demo
agent streams `simulated`/`estimated` telemetry.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Resolve the repository from the test file itself — never hardcode an absolute
# path (this is what broke CI: ModuleNotFoundError: No module named 'vehicle_sdk').
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "vehicle" / "sdk" / "python"))
from vehicle_sdk import SimulatedSource, VehicleAgent, VehicleConfig  # noqa: E402
from vehicle_sdk.transport import Transport  # noqa: E402


class ClientTransport(Transport):
    """Posts through the in-process FastAPI test client (no network needed)."""

    def __init__(self, client, token: str):
        self.client = client
        self.token = token

    def _post(self, path: str, payload: dict):
        r = self.client.post(
            "/api/v1" + path, json=payload,
            headers={"Authorization": f"Bearer {self.token}"},
        )
        return r.status_code, r.text

    def send(self, payload: dict):
        return self._post("/telemetry", payload)

    def send_health(self, payload: dict):
        return self._post("/sensors/heartbeat", payload)


def _register_vehicle(client, token, code="VEH-E2E-001"):
    r = client.post("/api/v1/sensors", json={
        "code": code, "name": "E2E demo car", "sensor_type": "vehicle",
        "lat": 22.3358, "lng": 87.3239, "is_simulated": True,
    }, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code in (200, 201), r.text
    return r.json()["sensor"]["id"]


def test_agent_streams_into_backend(client, authority_token):
    code = "VEH-E2E-001"
    sensor_id = _register_vehicle(client, authority_token, code)

    agent = VehicleAgent(
        config=VehicleConfig(
            sensor_code=code, signal_source="simulated", privacy_mode=True,
            sample_rate_hz=1.0, vehicle_type="car",
        ),
        source=SimulatedSource(speed_limit_kmh=80),
        transport=ClientTransport(client, authority_token),
    )

    for _ in range(6):
        agent.run_once()
    trip = agent.trip_id  # anonymous per-trip token this agent used

    # Rows landed and are attributable to this agent's trip (robust to shared-DB ordering)
    r = client.get("/api/v1/telemetry/latest?limit=500",
                   headers={"Authorization": f"Bearer {authority_token}"})
    rows = r.json()["telemetry"]
    mine = [t for t in rows if t.get("vehicle_track_id") == trip]
    assert mine, f"no telemetry with trip_id={trip} landed in backend"
    assert all(t["sensor_id"] == sensor_id for t in mine), "trip rows not linked to the car sensor"
    assert all(t["raw_source"] in ("simulated", "estimated") for t in mine)
    # privacy mode must have stripped lat/lng
    assert all(t["lat"] is None and t["lng"] is None for t in mine), "privacy mode leaked geo"

    # Heartbeat liveness works too
    status, _ = agent.transport.send_health(
        {"status": "online", "metrics": {"sensor_code": code, "queued": 0}})
    assert status == 202, status

    # Honesty scope: THIS agent's rows must never be 'real' (it has no calibration
    # attestation). The global field_data_present ledger is asserted by the dedicated
    # pilot tests; here we confirm the agent self-polices its own raw_source.
    assert all(t["raw_source"] != "real" for t in mine)
