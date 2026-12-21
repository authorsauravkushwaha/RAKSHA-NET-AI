from datetime import timedelta

from app.models import FieldReport, utcnow


URL = "/api/v1/field-reports"


def test_public_intake_private_review_and_expiring_map(client, authority_token, driver_token, db_session):
    staff = {"Authorization": f"Bearer {authority_token}"}
    driver = {"Authorization": f"Bearer {driver_token}"}
    payload = {"kind": "road", "category": "flooding", "location": "Test district road",
               "details": "Private raw fixture observation", "lat": 20.27, "lng": 85.84, "urgent": True}
    data = client.post(URL, json=payload)
    assert data.status_code == 201
    key = data.json()["id"]
    assert key not in client.get(URL + "/active").text
    assert client.get(URL + "/queue").status_code == 401
    assert client.get(URL + "/queue", headers=driver).status_code == 403
    assert client.get(URL + "/queue", headers=staff).json()["reports"][0]["id"] == key
    decision = {"decision": "publish", "note": "Reviewed fixture flooding report"}
    assert client.patch(f"{URL}/{key}", json=decision).status_code == 401
    assert client.patch(f"{URL}/{key}", headers=staff, json=decision).status_code == 200
    public = client.get(URL + "/active").json()["reports"]
    assert public == [{"id": key, "category": "flooding", "lat": 20.27, "lng": 85.84,
                       "summary": decision["note"], "expires_at": public[0]["expires_at"]}]
    assert client.patch(f"{URL}/{key}", headers=staff, json=decision).status_code == 409
    db_session.get(FieldReport, key).expires_at = utcnow() - timedelta(seconds=1)
    db_session.commit()
    assert key not in client.get(URL + "/active").text
    assert client.patch(f"{URL}/{key}", headers=staff, json={"decision": "close", "note": "Fixture road reopened"}).status_code == 200


def test_gateway_observation_cannot_become_map_advisory(client, authority_token):
    staff = {"Authorization": f"Bearer {authority_token}"}
    payload = {"kind": "gateway", "category": "power_cut", "location": "Fixture gateway",
               "details": "Synthetic bench restart measurement"}
    result = client.post(URL, json=payload)
    assert result.status_code == 201
    key = result.json()["id"]
    rejected = client.patch(f"{URL}/{key}", headers=staff, json={"decision": "publish", "note": "Do not publish this"})
    assert rejected.status_code == 422
    assert key not in client.get(URL + "/active").text
    assert client.post(URL, json={**payload, "lat": 20.3}).status_code == 422
    assert client.post(URL, json={**payload, "kind": "road", "category": "flooding", "lat": 28, "lng": 85}).status_code == 422
