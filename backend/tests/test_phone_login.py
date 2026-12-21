from app.api import deps
from app.core.config import Settings
from app.services import otp, otp_delivery


def test_phone_signup_uses_canonical_recipient_and_never_echoes_real_sms(client, monkeypatch):
    def delivery(target, code, purpose, ttl):
        delivered[target] = code
        return otp_delivery.DeliveryResult("msg91", "sms")

    delivered = {}
    monkeypatch.setattr(otp_delivery, "send_otp", delivery)
    for number, normalized in [("98765 54321", "+919876554321"), ("+91 87655 54321", "+918765554321")]:
        response = client.post("/api/v1/auth/otp/request", json={"target": number})
        assert response.status_code == 200, response.text
        assert "dev_otp" not in response.json()
        data = {"target": normalized, "code": delivered[normalized]}
        verified = client.post("/api/v1/auth/otp/verify", json=data)
        assert verified.status_code == 200, verified.text
        assert verified.json()["user"]["role"] == "DRIVER"
        assert verified.json()["user"]["phone"] == normalized
        assert client.post("/api/v1/auth/otp/verify", json=data).status_code == 400


def test_demo_credentials_are_blocked_without_demo_mode(client, authority_token, monkeypatch):
    monkeypatch.setattr(deps, "get_settings", lambda: Settings(seed_demo_data=False, _env_file=None))
    assert client.post("/api/v1/auth/login", json={
        "email": "authority@raksha-net.demo", "password": "Authority@Raksha123",
    }).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {authority_token}"}).status_code == 401


def test_log_provider_unavailable_outside_demo_mode(client, monkeypatch):
    monkeypatch.setattr(otp, "get_settings", lambda: Settings(seed_demo_data=False, _env_file=None))
    assert client.post("/api/v1/auth/otp/request", json={"target": "+919876555432"}).status_code == 503


def test_redis_verification_consumes_code_once_under_concurrency(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    import fakeredis

    store = fakeredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr(otp, "get_redis", lambda: store)
    target = "+919876555433"
    store.setex(otp._key("login", target), 60, f"{otp._hash_code(target, '123456')}|0")

    def verify():
        try:
            return otp.verify_otp(target, "123456")
        except otp.OTPError:
            return False

    with ThreadPoolExecutor(max_workers=4) as executor:
        assert sum(executor.map(lambda _: verify(), range(4))) == 1
