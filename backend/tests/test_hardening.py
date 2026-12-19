"""Deployment-hardening regression tests: security headers, rate limiting,
production configuration gate and OTP delivery adapters."""
import httpx
import pytest

from app.core.config import Settings
from app.services import otp_delivery
from tests.conftest import auth


def test_security_headers_on_api(client):
    r = client.get("/api/v1/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Content-Security-Policy"].startswith("default-src 'none'")
    assert r.headers["Cache-Control"] == "no-store"
    assert "X-Request-ID" in r.headers


def test_request_id_is_propagated(client):
    r = client.get("/api/v1/health", headers={"X-Request-ID": "abc-123"})
    assert r.headers["X-Request-ID"] == "abc-123"


def test_docs_have_relaxed_csp_and_load(client):
    r = client.get("/api/docs")
    assert r.status_code == 200
    assert "cdn.jsdelivr.net" in r.headers["Content-Security-Policy"]


def test_rate_limit_headers_and_429(client):
    # auth budget is the smallest (20/min by default); burn it with bad logins
    last = None
    for _ in range(25):
        last = client.post("/api/v1/auth/login", json={"email": "x@y.zz", "password": "nope-nope-1"})
        if last.status_code == 429:
            break
    assert last is not None and last.status_code == 429, last.text
    assert last.headers["Retry-After"].isdigit()
    assert last.json()["scope"] == "auth"


def test_health_is_exempt_from_rate_limit(client):
    for _ in range(5):
        assert client.get("/api/v1/health").status_code == 200


def test_production_gate_lists_every_problem():
    s = Settings(environment="production", secret_key="dev-only-change-me-in-production",
                 database_url="sqlite:///x.db", redis_url="", cors_origins="http://example.com",
                 otp_provider="log", rate_limit_per_minute=0, _env_file=None)
    problems = s.production_problems()
    joined = " ".join(problems)
    for needle in ("SECRET_KEY", "SQLite", "REDIS_URL", "plaintext http", "OTP_PROVIDER=log", "RATE_LIMIT"):
        assert needle in joined, needle
    with pytest.raises(RuntimeError):
        s.validate_production()


def test_production_gate_accepts_hardened_config():
    s = Settings(environment="production", secret_key="a-very-long-random-secret-key-0123456789",
                 database_url="postgresql+psycopg://u:p@db:5432/rakshanet", redis_url="redis://redis:6379/0",
                 cors_origins="https://control.example.org", otp_provider="webhook",
                 otp_webhook_url="https://sms.example.org/send", seed_demo_data=False,
                 bootstrap_admin_email="ops@example.org", bootstrap_admin_password="a-strong-bootstrap-pw",
                 _env_file=None)
    assert s.production_problems() == []


def test_development_is_not_gated():
    assert Settings(environment="development", _env_file=None).production_problems() == []


def _reset_auth_budget():
    """Clear the auth rate-limit window the 429 test above exhausted."""
    from tests.conftest import clear_redis_keys
    clear_redis_keys("rl:auth:*")


# ---------------------------------------------------------------- OTP adapters
def _settings(monkeypatch, **kw):
    s = Settings(_env_file=None, **kw)
    monkeypatch.setattr(otp_delivery, "get_settings", lambda: s)
    return s


def test_webhook_provider_posts_json(monkeypatch):
    _settings(monkeypatch, otp_provider="webhook", otp_webhook_url="https://gw.example/send", otp_api_key="k1")
    seen = {}

    def handler(req: httpx.Request):
        seen["auth"] = req.headers.get("authorization")
        seen["body"] = req.read()
        return httpx.Response(200, json={"id": "msg-1"})

    res = otp_delivery.send_otp("+919830000005", "123456", "login", 300, transport=httpx.MockTransport(handler))
    assert res.provider == "webhook" and res.reference == "msg-1" and res.channel == "sms"
    assert seen["auth"] == "Bearer k1"
    assert b"123456" in seen["body"] and b"+919830000005" in seen["body"]


def test_msg91_provider_success_and_rejection(monkeypatch):
    _settings(monkeypatch, otp_provider="msg91", otp_api_key="authkey", otp_template_id="tpl")
    ok = httpx.MockTransport(lambda r: httpx.Response(200, json={"type": "success", "request_id": "r9"}))
    res = otp_delivery.send_otp("+919830000005", "654321", "login", 300, transport=ok)
    assert res.provider == "msg91" and res.reference == "r9"
    bad = httpx.MockTransport(lambda r: httpx.Response(200, json={"type": "error", "message": "invalid template"}))
    with pytest.raises(otp_delivery.DeliveryError):
        otp_delivery.send_otp("+919830000005", "654321", "login", 300, transport=bad)


def test_twilio_provider_uses_basic_auth(monkeypatch):
    _settings(monkeypatch, otp_provider="twilio", otp_api_key="ACxxx:tok", otp_sender_id="+10000000000")

    def handler(req: httpx.Request):
        assert req.headers["authorization"].startswith("Basic ")
        assert "ACxxx" in str(req.url)
        return httpx.Response(201, json={"sid": "SM1"})

    res = otp_delivery.send_otp("+919830000005", "111111", "login", 300, transport=httpx.MockTransport(handler))
    assert res.reference == "SM1"


def test_network_failure_raises_delivery_error(monkeypatch):
    _settings(monkeypatch, otp_provider="webhook", otp_webhook_url="https://gw.example/send")

    def boom(_):
        raise httpx.ConnectError("down")

    with pytest.raises(otp_delivery.DeliveryError):
        otp_delivery.send_otp("+919830000005", "1", "login", 300, transport=httpx.MockTransport(boom))


def test_log_provider_refused_in_production(monkeypatch):
    _settings(monkeypatch, environment="production", otp_provider="log")
    with pytest.raises(otp_delivery.DeliveryError):
        otp_delivery.send_otp("+919830000005", "1", "login", 300)


def test_otp_request_reports_not_sent_when_delivery_fails(client, monkeypatch):
    def fail(*a, **k):
        raise otp_delivery.DeliveryError("gateway down")
    monkeypatch.setattr(otp_delivery, "send_otp", fail)
    _reset_auth_budget()
    r = client.post("/api/v1/auth/otp/request", json={"target": "+919830000099", "purpose": "login"})
    assert r.status_code == 502
    # code was discarded, so verifying anything must fail
    r = client.post("/api/v1/auth/otp/verify", json={"target": "+919830000099", "code": "000000", "purpose": "login"})
    assert r.status_code in (400, 401, 404, 422)


def test_demo_reset_refused_without_demo_dataset(client, dispatcher_token, monkeypatch):
    from app.core import config
    s = config.Settings(_env_file=None, seed_demo_data=False)
    monkeypatch.setattr(config, "get_settings", lambda: s)
    r = client.post("/api/v1/simulation/reset", headers=auth(dispatcher_token))
    assert r.status_code == 403
    assert "real incident records" in r.json()["detail"]


def test_production_gate_blocks_implicit_demo_seed(monkeypatch):
    monkeypatch.delenv("SEED_DEMO_DATA", raising=False)
    s = Settings(environment="production", secret_key="a-very-long-random-secret-key-0123456789",
                 database_url="postgresql+psycopg://u:p@db:5432/r", redis_url="redis://redis:6379/0",
                 cors_origins="https://c.example.org", otp_provider="webhook",
                 otp_webhook_url="https://sms.example.org/send", _env_file=None)
    assert any("SEED_DEMO_DATA" in p for p in s.production_problems())
    s2 = Settings(environment="production", secret_key="a-very-long-random-secret-key-0123456789",
                  database_url="postgresql+psycopg://u:p@db:5432/r", redis_url="redis://redis:6379/0",
                  cors_origins="https://c.example.org", otp_provider="webhook",
                  otp_webhook_url="https://sms.example.org/send", seed_demo_data=False,
                  bootstrap_admin_email="ops@example.org", bootstrap_admin_password="a-strong-bootstrap-pw",
                  _env_file=None)
    assert s2.production_problems() == []


def test_bootstrap_admin_created_once(db_session):
    from app.services.seed import bootstrap_admin
    from app.models import User
    # demo admin already exists in the test DB -> no second admin is created
    assert bootstrap_admin(db_session, "second@example.org", "a-strong-bootstrap-pw") is False
    assert db_session.query(User).filter_by(email="second@example.org").first() is None


def test_device_credential_binds_telemetry_to_the_physical_sensor(client, authority_token):
    """Audit item 82: a user token alone must not impersonate a deployed device."""
    A = auth(authority_token)
    code = "RAD-BIND-001"
    r = client.post("/api/v1/sensors", headers=A, json={
        "code": code, "name": "Binding test radar", "sensor_type": "radar",
        "lat": 22.3358, "lng": 87.3239, "is_simulated": False})
    if r.status_code == 409:
        sensor = next(s for s in client.get("/api/v1/sensors", headers=A).json()["sensors"]
                      if s["code"] == code)
    else:
        sensor = r.json()["sensor"]

    cred = client.post(f"/api/v1/sensors/{sensor['id']}/device-credential?rotate=true", headers=A)
    assert cred.status_code == 201, cred.text
    secret = cred.json()["device_secret"]

    payload = {"sensor_code": code, "speed_kmh": 64.0, "raw_source": "estimated"}
    denied = client.post("/api/v1/telemetry", headers=A, json=payload)
    assert denied.status_code == 403

    accepted = client.post("/api/v1/telemetry", headers={**A, "X-Device-Secret": secret}, json=payload)
    assert accepted.status_code == 201
    assert client.get("/api/v1/sensors", headers=A).json()["sensors"]
