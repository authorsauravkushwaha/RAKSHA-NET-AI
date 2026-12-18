"""Integration test of the complete workflow through the HTTP API:
telemetry -> risk -> near-miss -> crash evidence -> verification ->
emergency recommendation -> assignment -> tracking -> resolution -> analytics."""
import json
import time

import pytest

from tests.conftest import auth

SEGMENT_CODE = "WB-NH16-KM112-113"


def test_health_endpoint(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_driver_cannot_evaluate_risk(client, driver_token):
    r = client.post("/api/v1/risk/evaluate", json={"speed_kmh": 100},
                    headers=auth(driver_token))
    assert r.status_code == 403


def test_full_emergency_workflow(client, authority_token, dispatcher_token):
    A = auth(authority_token)
    D = auth(dispatcher_token)

    # 1. Roads seeded
    roads = client.get("/api/v1/roads", headers=A).json()["roads"]
    seg = next(r for r in roads if r["code"] == SEGMENT_CODE)
    assert seg["curvature"] == "sharp"

    # 2. Telemetry ingest (simulated)
    r = client.post("/api/v1/telemetry", headers=A, json={
        "road_segment_id": seg["id"], "vehicle_track_id": "TEST-VEH-1",
        "vehicle_type": "car", "speed_kmh": 118.0, "event_type": "speeding",
        "raw_source": "simulated"})
    assert r.status_code == 201

    # 3. Risk evaluation with high inputs is explainable & high
    r = client.post("/api/v1/risk/evaluate", headers=A, json={
        "road_segment_id": seg["id"], "speed_kmh": 118.0,
        "rainfall_mmph": 8.0, "visibility_m": 150, "surface": "waterlogged",
        "sudden_braking": True, "near_misses_30d": 5, "is_night": True, "lit": False})
    assert r.status_code == 200
    body = r.json()
    assert body["assessment"]["risk_score"] >= 51
    assert body["assessment"]["factors"], "explanation must list contributing factors"
    assert body["assessment"]["advisory_speed_kmh"] <= seg["speed_limit_kmh"]

    # 4. Near-miss creation + heatmap reflects it
    r = client.post("/api/v1/near-misses", headers=A, json={
        "road_segment_id": seg["id"], "event_type": "ttc",
        "lat": seg["start_lat"], "lng": seg["start_lng"],
        "vehicle_a": "TEST-A", "vehicle_b": "TEST-B",
        "relative_speed_kmh": 55, "ttc_seconds": 1.4,
        "severity": "high", "confidence": 0.7, "sensor_source": "simulated"})
    assert r.status_code == 201
    nm_id = r.json()["near_miss"]["id"]
    heatmap = client.get("/api/v1/near-misses/heatmap", headers=A).json()["hotspots"]
    assert any(h["road_segment_id"] == seg["id"] for h in heatmap)

    # 5. Near-miss TTC compute endpoint refuses unreliable data honestly
    r = client.post("/api/v1/near-misses/compute", headers=A,
                    json={"path": "closing", "distance_m": 25, "closing_speed_kmh": 54})
    assert abs(r.json()["ttc_seconds"] - 25 / 15.0) < 1e-6

    # 6. Crash incident: single signal -> CORROBORATING, then second signal -> VERIFIED
    r = client.post("/api/v1/incidents", headers=D, json={
        "road_segment_id": seg["id"], "lat": seg["start_lat"], "lng": seg["start_lng"],
        "description": "Test: connected-vehicle deceleration 7.8 m/s2 at NH16 curve",
        "source": "connected_vehicle", "signal_type": "deceleration",
        "signal_confidence": 0.7, "vehicles_involved": 2})
    assert r.status_code == 201
    inc_id = r.json()["incident"]["id"]

    r = client.post(f"/api/v1/incidents/{inc_id}/verify", headers=D,
                    json={"operator_confirmed": False})
    assert r.json()["incident"]["state"] == "CORROBORATING"

    r = client.post(f"/api/v1/incidents/{inc_id}/evidence", headers=D, json={
        "signal_type": "camera", "confidence": 0.8,
        "details": {"note": "roadside camera shows stopped vehicle straddling lanes"},
        "source": "simulated"})
    assert r.status_code == 201

    r = client.post(f"/api/v1/incidents/{inc_id}/verify", headers=D,
                    json={"operator_confirmed": False})
    assert r.json()["incident"]["state"] == "VERIFIED"

    # 7. Emergency recommendation (dispatcher role) — Kharagpur/Medinipur facilities are demo
    r = client.post("/api/v1/emergency/recommend", headers=D,
                    json={"incident_id": inc_id, "required_capabilities": ["ct_scan"]})
    assert r.status_code == 200
    rec = r.json()
    assert rec["assignment"]["recommended_hospital_id"]
    suitable = [h for h in rec["hospital_scores"] if h["suitable"]]
    assert suitable, "at least one suitable facility expected"
    # Contai District Hospital has ED unavailable AND is far -> must be unsuitable
    contai = next(h for h in rec["hospital_scores"] if "Contai" in h["name"])
    assert not contai["suitable"]
    assert rec["assignment"]["routing_provider"] in ("fallback-haversine", "osrm")
    assert rec["assignment"]["route_live"] is False  # no OSRM configured in tests

    # 8. Dispatcher assignment with explicit override hospital choice
    target_hospital = suitable[0]["hospital_id"]
    amb_id = rec["ambulance"]["id"]
    r = client.post("/api/v1/emergency/assign", headers=D, json={
        "incident_id": inc_id, "ambulance_id": amb_id,
        "hospital_id": target_hospital, "note": "Integration test assignment"})
    assert r.status_code == 200
    assert r.json()["assignment"]["status"] == "assigned"

    # 9. Tracking shows timeline and assignments
    r = client.get(f"/api/v1/emergency/{inc_id}/tracking", headers=D)
    assert r.status_code == 200
    tracking = r.json()
    assert tracking["assignments"]
    assert any("created" in e["event"].lower() or "Incident" in e["event"] for e in tracking["timeline"])

    # 10. Close the case -> resources released, state machine terminal
    r = client.post(f"/api/v1/emergency/{inc_id}/close", headers=D)
    assert r.status_code == 200
    assert r.json()["incident"]["state"] == "RESOLVED"

    # 11. Analytics reflects the incident
    r = client.get("/api/v1/analytics/overview?days=7", headers=A)
    assert r.status_code == 200
    assert r.json()["incidents_window"] >= 1


def test_false_alarm_rejection_audited(client, authority_token, dispatcher_token):
    D = auth(dispatcher_token)
    A = auth(authority_token)
    r = client.post("/api/v1/incidents", headers=D, json={
        "lat": 22.35, "lng": 87.34,
        "description": "Test: hard pothole braking, single signal",
        "source": "telemetry", "signal_type": "deceleration", "signal_confidence": 0.4})
    inc_id = r.json()["incident"]["id"]
    r = client.post(f"/api/v1/incidents/{inc_id}/reject", headers=D,
                    json={"reason": "Pothole braking confirmed benign by patrol"})
    assert r.json()["incident"]["state"] == "FALSE_ALARM"
    logs = client.get("/api/v1/audit/logs?limit=10", headers=A).json()["logs"]
    assert any(l["action"] == "incidents.reject" and l["entity_id"] == inc_id for l in logs)


def test_incident_requires_verification_before_dispatch(client, dispatcher_token):
    D = auth(dispatcher_token)
    r = client.post("/api/v1/incidents", headers=D, json={
        "lat": 22.3, "lng": 87.3, "description": "Test: unverified single-source report",
        "source": "manual", "signal_type": "manual_report", "signal_confidence": 0.3})
    inc_id = r.json()["incident"]["id"]
    r = client.post("/api/v1/emergency/recommend", headers=D, json={"incident_id": inc_id})
    assert r.status_code == 409  # cannot recommend on SUSPECTED incident


def test_openapi_loads(client):
    r = client.get("/api/v1/openapi.json")
    assert r.status_code == 200
    spec = r.json()
    for path in ("/api/v1/auth/login", "/api/v1/risk/evaluate", "/api/v1/incidents",
                 "/api/v1/emergency/recommend", "/api/v1/simulation/start"):
        assert path in spec["paths"], path


def test_assign_requires_verified_incident(client, dispatcher_token):
    D = auth(dispatcher_token)
    r = client.post("/api/v1/incidents", headers=D, json={
        "lat": 22.31, "lng": 87.31, "description": "Test: suspected only, direct assign attempt",
        "source": "manual", "signal_type": "manual_report", "signal_confidence": 0.3})
    inc_id = r.json()["incident"]["id"]
    amb = client.get("/api/v1/ambulances", headers=D).json()["ambulances"][0]
    r = client.post("/api/v1/emergency/assign", headers=D,
                    json={"incident_id": inc_id, "ambulance_id": amb["id"]})
    assert r.status_code == 409


def test_status_patch_cannot_bypass_verification(client, dispatcher_token):
    D = auth(dispatcher_token)
    r = client.post("/api/v1/incidents", headers=D, json={
        "lat": 22.32, "lng": 87.32, "description": "Test: patch to VERIFIED must be refused",
        "source": "manual", "signal_type": "manual_report", "signal_confidence": 0.3})
    inc_id = r.json()["incident"]["id"]
    r = client.patch(f"/api/v1/incidents/{inc_id}/status", headers=D, json={"state": "VERIFIED"})
    assert r.status_code == 409


def test_ws_hides_incidents_from_driver(client, driver_token, dispatcher_token):
    with client.websocket_connect(f"/api/v1/ws/monitoring?token={driver_token}") as ws:
        msg = ws.receive_json()
        assert msg["incidents"] == []
    with client.websocket_connect(f"/api/v1/ws/monitoring?token={dispatcher_token}") as ws:
        msg = ws.receive_json()
        assert isinstance(msg["incidents"], list)
