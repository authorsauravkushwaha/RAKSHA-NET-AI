"""Hardening tests for audit integrity, idempotency, consensus and state guards."""
from datetime import datetime, timedelta, timezone

from tests.conftest import auth


def test_audit_chain_is_tamper_evident(client, authority_token, db_session):
    from app.models import AuditLog

    A = auth(authority_token)
    client.post("/api/v1/incidents", headers=A, json={
        "lat": 22.36, "lng": 87.36, "description": "Audit chain probe",
        "source": "manual", "signal_type": "manual_report", "signal_confidence": 0.3})

    status = client.get("/api/v1/audit/verify", headers=A).json()
    assert status["valid"] is True
    assert status["checked"] >= 1

    row = (db_session.query(AuditLog)
           .filter(AuditLog.entry_hash.isnot(None))
           .order_by(AuditLog.created_at.asc()).first())
    row.details = '{"tampered": true}'
    db_session.commit()

    broken = client.get("/api/v1/audit/verify", headers=A).json()
    assert broken["valid"] is False
    assert broken["broken_at"]


def test_idempotent_incident_creation(client, dispatcher_token):
    D = auth(dispatcher_token)
    body = {"lat": 22.37, "lng": 87.37, "description": "Idempotency probe incident",
            "source": "manual", "signal_type": "manual_report", "signal_confidence": 0.3}
    headers = {**D, "Idempotency-Key": "test-key-001"}
    first = client.post("/api/v1/incidents", headers=headers, json=body)
    second = client.post("/api/v1/incidents", headers=headers, json=body)
    assert first.status_code == second.status_code == 201
    assert first.json()["incident"]["id"] == second.json()["incident"]["id"]
    assert second.json()["idempotent_replay"] is True

    changed = client.post("/api/v1/incidents", headers=headers,
                          json={**body, "description": "different body"})
    assert changed.status_code == 422


def test_resolved_incident_cannot_be_reverified_or_warned(client, dispatcher_token):
    D = auth(dispatcher_token)
    inc = client.post("/api/v1/incidents", headers=D, json={
        "lat": 22.38, "lng": 87.38, "description": "Terminal state probe",
        "source": "manual", "signal_type": "manual_report", "signal_confidence": 0.5}).json()["incident"]
    inc_id = inc["id"]

    # VERIFIED then resolve via the emergency close path
    client.post(f"/api/v1/incidents/{inc_id}/evidence", headers=D, json={
        "signal_type": "camera", "confidence": 0.8, "device_id": "CAM-TERM-1"})
    client.post(f"/api/v1/incidents/{inc_id}/verify", headers=D, json={"operator_confirmed": False})
    assert client.get(f"/api/v1/incidents/{inc_id}", headers=D).json()["incident"]["state"] == "VERIFIED"
    client.post(f"/api/v1/emergency/{inc_id}/close", headers=D)

    r = client.post(f"/api/v1/incidents/{inc_id}/verify", headers=D,
                    json={"operator_confirmed": True})
    assert r.status_code == 409

    r = client.post(f"/api/v1/incidents/{inc_id}/secondary-hazard", headers=D)
    assert r.status_code == 409


def test_operator_confirmation_does_not_regress_dispatch_state(client, dispatcher_token):
    D = auth(dispatcher_token)
    inc_id = client.post("/api/v1/incidents", headers=D, json={
        "lat": 22.39, "lng": 87.39, "description": "Dispatch lifecycle probe",
        "source": "manual", "signal_type": "manual_report", "signal_confidence": 0.4}).json()["incident"]["id"]
    client.post(f"/api/v1/incidents/{inc_id}/evidence", headers=D, json={
        "signal_type": "camera", "confidence": 0.8, "device_id": "CAM-DL-1"})
    client.post(f"/api/v1/incidents/{inc_id}/verify", headers=D, json={"operator_confirmed": False})
    client.post("/api/v1/emergency/recommend", headers=D, json={"incident_id": inc_id})
    state = client.get(f"/api/v1/incidents/{inc_id}", headers=D).json()["incident"]["state"]
    assert state == "DISPATCH_PENDING"

    r = client.post(f"/api/v1/incidents/{inc_id}/verify", headers=D,
                    json={"operator_confirmed": True}).json()
    assert r["incident"]["state"] == "DISPATCH_PENDING"
    assert r["decision"]["state_preserved"] is True


def test_incident_initial_severity_is_evidence_derived(client, dispatcher_token):
    D = auth(dispatcher_token)
    body = client.post("/api/v1/incidents", headers=D, json={
        "lat": 22.40, "lng": 87.40, "description": "Severity estimate probe",
        "source": "camera", "signal_type": "camera", "signal_confidence": 0.85,
        "signal_device_id": "CAM-SEV-1", "vehicles_involved": 2}).json()
    assert body["incident"]["severity"] in ("moderate", "major")
    assert body["incident"]["severity_basis"]["basis"]
    assert body["initial_signal_provenance"]["recorded"] is True


def test_consent_ledger_records_and_withdraws(client, driver_token):
    T = auth(driver_token)
    assert client.post("/api/v1/users/me/consent", headers=T,
                       json={"purpose": "location", "granted": True}).status_code == 201
    assert client.post("/api/v1/users/me/consent", headers=T,
                       json={"purpose": "location", "granted": False}).status_code == 201
    state = client.get("/api/v1/users/me/consent", headers=T).json()
    assert state["consent"]["location"]["granted"] is False
    assert len([h for h in state["history"] if h["purpose"] == "location"]) == 2


def test_hospital_capacity_update_is_audited(client, authority_token):
    A = auth(authority_token)
    hospital = client.get("/api/v1/hospitals", headers=A).json()["hospitals"][0]
    r = client.patch(f"/api/v1/hospitals/{hospital['id']}/capacity?ed_beds_available=4&ed_capacity=20",
                     headers=A)
    assert r.status_code == 200
    assert r.json()["hospital"]["ed_beds_available"] == 4
    logs = client.get("/api/v1/audit/logs?limit=20", headers=A).json()["logs"]
    assert any(log["action"] == "hospitals.capacity" for log in logs)
