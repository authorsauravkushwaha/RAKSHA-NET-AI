"""Vehicle-as-edge-node: backend accepts the in-vehicle SDK contract.

Proves the cloud side of the "install RAKSHA-NET in a car" pivot: a vehicle
onboard unit registers as a real (is_simulated=false) sensor of type 'vehicle',
and agent-style telemetry (incl. vehicle event types like harsh_braking) ingests
and flips the provenance ledger.
"""
from __future__ import annotations

import sys

import pytest

REPO = "/home/user/RAKSHA-NET-AI"
sys.path.insert(0, f"{REPO}/scripts/pilot")
import run_pilot  # noqa: E402


class ClientApi:
    def __init__(self, client):
        self.client = client

    def _call(self, method, path, token, body):
        r = self.client.request(method, "/api/v1" + path, json=body,
                                headers={"Authorization": f"Bearer {token}"})
        try:
            payload = r.json()
        except Exception:
            payload = r.text
        return r.status_code, payload

    def post(self, path, token, body=None):
        return self._call("POST", path, token, body)

    def get(self, path, token):
        return self._call("GET", path, token, None)


PILOT_CSV = """observed_at,road_segment_code,sensor_code,vehicle_track_id,vehicle_type,speed_kmh,heading_deg,lat,lng,event_type,method,calibration_ref
2026-12-18T08:15:04Z,WB-NH16-KM112-113,VEH-PILOT-01,trip-x1,car,92.0,90,22.3358,87.3239,harsh_braking,obd-can,CAL-2026-12-001
2026-12-18T08:16:40Z,WB-NH16-KM112-113,VEH-PILOT-01,trip-x2,truck,71.0,92,22.3358,87.3239,speeding,obd-can,CAL-2026-12-001
"""


@pytest.fixture()
def csv_path(tmp_path):
    p = tmp_path / "veh.csv"
    p.write_text(PILOT_CSV, encoding="utf-8")
    return str(p)


def test_vehicle_sensor_type_accepted(client, authority_token):
    api = ClientApi(client)
    status, body = api.post("/sensors", authority_token, {
        "code": "VEH-UNIT-001", "name": "Demo car IVU", "sensor_type": "vehicle",
        "lat": 22.3358, "lng": 87.3239, "is_simulated": False,
    })
    assert status in (200, 201), body
    assert body["sensor"]["sensor_type"] == "vehicle"
    assert body["sensor"]["is_simulated"] is False


def test_vehicle_telemetry_event_types_ingest(client, authority_token, csv_path):
    api = ClientApi(client)
    ok, _ = run_pilot.register_sensor(api, authority_token, "VEH-PILOT-01",
                                     "Pilot car IVU", "vehicle", 22.3358, 87.3239)
    assert ok
    sent, failed = run_pilot.ingest_csv(api, authority_token, csv_path)
    assert sent == 2 and failed == 0, (sent, failed)
    # vehicle-specific event types persisted
    r = client.get("/api/v1/telemetry/latest?limit=20",
                   headers={"Authorization": f"Bearer {authority_token}"})
    types = {t["event_type"] for t in r.json()["telemetry"]}
    assert "harsh_braking" in types and "speeding" in types


def test_vehicle_heartbeat_endpoint(client, authority_token):
    api = ClientApi(client)
    api.post("/sensors", authority_token, {
        "code": "VEH-HB-001", "name": "HB car", "sensor_type": "vehicle",
        "lat": 22.3, "lng": 87.3, "is_simulated": True})
    status, body = api.post("/sensors/heartbeat", authority_token, {
        "status": "online", "metrics": {"sensor_code": "VEH-HB-001", "queued": 0}})
    assert status == 202, body
    assert body["status"] == "online"


def test_vehicle_convoy_scenario_streams_estimated_telemetry(client):
    """The demo 'in-vehicle fleet streaming' scenario must actually emit telemetry
    attributed to the seeded vehicle sensors, honestly as raw_source='estimated'."""
    from app.core.database import SessionLocal
    from app.services.simulation import simulation_service
    from app.models import Sensor, TelemetryEvent

    db = SessionLocal()
    try:
        n_vehicles = db.query(Sensor).filter_by(sensor_type="vehicle").count()
        assert n_vehicles > 0, "no vehicle sensors seeded"
        simulation_service._scenario_vehicle_convoy(db)
        rows = db.query(TelemetryEvent).filter(
            TelemetryEvent.vehicle_track_id.like("tok-convoy-%")).all()
        assert rows, "convoy scenario produced no telemetry"
        assert all(r.raw_source == "estimated" for r in rows), \
            [r.raw_source for r in rows]
        assert all('"source": "in-vehicle-sdk"' in (r.meta or "") for r in rows)
    finally:
        db.close()
