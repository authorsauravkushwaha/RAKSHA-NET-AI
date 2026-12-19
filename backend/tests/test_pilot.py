"""End-to-end checks for the one-site pilot tooling (scripts/pilot/run_pilot.py).

These prove the *procedure* works against the real API: register a real sensor,
ingest a calibrated CSV row, and watch the provenance ledger flip to
`field_data_present=true` — the exact gate docs/pilot-protocol.md demands.
They also prove the safety-claim guards cannot be bypassed.
"""
from __future__ import annotations

import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "scripts", "pilot"))
import run_pilot  # noqa: E402


class ClientApi:
    """Adapts the in-process FastAPI TestClient to run_pilot's HttpApi shape."""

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
2026-12-18T08:15:04Z,WB-NH16-KM112-113,RAD-PILOT-01,tok-0001,car,64.3,90,22.3358,87.3239,vehicle,lidar,CAL-2026-12-001
2026-12-18T08:16:40Z,WB-NH16-KM112-113,RAD-PILOT-01,tok-0002,truck,71.0,92,22.3358,87.3239,speeding,lidar,CAL-2026-12-001
"""


@pytest.fixture()
def csv_path(tmp_path):
    p = tmp_path / "day1.csv"
    p.write_text(PILOT_CSV, encoding="utf-8")
    return str(p)


def test_pilot_pipeline_flips_provenance(client, authority_token, csv_path):
    api = ClientApi(client)

    # 1. register a REAL (non-simulated) sensor
    ok, body = run_pilot.register_sensor(
        api, authority_token, "RAD-PILOT-01", "Lidar WB-NH16 km112",
        "radar", 22.3358, 87.3239)
    assert ok, body
    # ledger baseline (shared DB may already hold measured rows from other tests)
    _, ledger0 = run_pilot.check_provenance(api, authority_token)
    baseline = ledger0["telemetry"]["measured"]

    # 2. dry-run validates
    dry_ok, msg = run_pilot.dry_run_csv(csv_path)
    assert dry_ok, msg

    # 3. ingest
    sent, failed = run_pilot.ingest_csv(api, authority_token, csv_path)
    assert sent == 2 and failed == 0, (sent, failed)

    # 4. provenance ledger grows by exactly our 2 attested real rows
    present, ledger = run_pilot.check_provenance(api, authority_token)
    assert present is True
    assert ledger["telemetry"]["measured"] == baseline + 2


def test_provenance_rejects_plate_like_id(client, authority_token, tmp_path):
    """The ingest parser must refuse number-plate shaped track ids."""
    bad = tmp_path / "bad.csv"
    bad.write_text(
        "observed_at,road_segment_code,sensor_code,vehicle_track_id,vehicle_type,"
        "speed_kmh,event_type,method,calibration_ref\n"
        "2026-12-18T08:15:04Z,WB-NH16-KM112-113,RAD-PILOT-01,WB12AB1234,car,64.3,"
        "vehicle,lidar,CAL-2026-12-001\n", encoding="utf-8")
    ok, msg = run_pilot.dry_run_csv(str(bad))
    assert ok is False
    assert "number plate" in msg


def test_safety_claim_guard_refuses():
    """--assert-safety-claim and missing --ack are rejected by design (exit 2)."""
    base = ["python3", os.path.join(REPO, "scripts", "pilot", "run_pilot.py"),
            "--api", "http://x", "--token", "t",
            "--sensor-code", "R", "--sensor-name", "n", "--lat", "1", "--lng", "1",
            "--csv", os.path.join(REPO, "README.md"),
            "--site-code", "WB-NH16-KM112-113", "--authority-ref", "X", "--calibration-ref", "Y"]
    r1 = __import__("subprocess").run(base + ["--assert-safety-claim"],
                                      capture_output=True, text=True)
    assert r1.returncode == 2
    r2 = __import__("subprocess").run(base, capture_output=True, text=True)
    assert r2.returncode == 2


def test_report_carries_no_safety_claim(csv_path):
    args = run_pilot.main.__wrapped__ if hasattr(run_pilot.main, "__wrapped__") else None
    # Build a report object without touching the network.
    report = run_pilot.build_report(
        type("A", (), {
            "site_code": "WB-NH16-KM112-113", "sensor_code": "RAD-PILOT-01",
            "sensor_type": "radar", "lat": "22.3", "lng": "87.3",
            "authority_ref": "X", "calibration_ref": "Y"})(),
        True, True, "ok", 2, 0, True,
        {"telemetry": {"measured": 2, "by_source": {"real": 2}}, "field_data_present": True})
    assert "NO SAFETY-IMPACT CLAIM" in report
    assert "crash" in report.lower()
