"""Redis-backed OTP, sessions, rate limiting and cache — tested against fakeredis."""
from __future__ import annotations

import fakeredis
import pytest

from app.core.config import get_settings
from app.core import redis_client
from app.services import otp as otp_service
from app.services import sessions as session_service
from app.services import cache as cache_service


@pytest.fixture(autouse=True)
def fake_redis(monkeypatch):
    client = fakeredis.FakeStrictRedis(decode_responses=True)
    monkeypatch.setattr(redis_client, "_client", client)
    monkeypatch.setattr(redis_client, "_shim", None)
    yield client
    redis_client._client = None
    redis_client._shim = None


@pytest.fixture(autouse=True)
def dev_settings(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "environment", "development")
    monkeypatch.setattr(s, "otp_ttl_seconds", 300)
    monkeypatch.setattr(s, "otp_max_attempts", 3)
    monkeypatch.setattr(s, "otp_resend_cooldown_seconds", 0)
    monkeypatch.setattr(s, "otp_requests_per_hour", 5)
    return s


def test_otp_request_dev_returns_dev_code():
    out = otp_service.request_otp("+919830000005")
    assert set(out) >= {"message", "delivery", "expires_in_seconds", "dev_otp"}
    assert len(out["dev_otp"]) == 6 and out["dev_otp"].isdigit()


def test_otp_verify_success_and_single_use():
    req = otp_service.request_otp("+919830000005")
    assert otp_service.verify_otp("+919830000005", req["dev_otp"]) is True
    with pytest.raises(otp_service.OTPError):  # replay fails
        otp_service.verify_otp("+919830000005", req["dev_otp"])


def test_otp_attempts_lockout():
    req = otp_service.request_otp("+919830000009")
    bad = "000000" if req["dev_otp"] != "000000" else "111111"
    for _ in range(3):
        with pytest.raises(otp_service.OTPError):
            otp_service.verify_otp("+919830000009", bad)
    with pytest.raises(otp_service.OTPError) as exc:
        otp_service.verify_otp("+919830000009", bad)
    assert exc.value.status_code == 429


def test_otp_hourly_cap(monkeypatch):
    for _ in range(5):
        otp_service.request_otp("cap-test@raksha.net")
    with pytest.raises(otp_service.OTPError) as exc:
        otp_service.request_otp("cap-test@raksha.net")
    assert exc.value.status_code == 429


def test_session_register_and_revoke():
    session_service.register_session("u1", "jti-abc", 3600)
    assert session_service.is_refresh_live("u1", "jti-abc") is True
    session_service.revoke_refresh("u1", "jti-abc")
    assert session_service.is_refresh_live("u1", "jti-abc") is False


def test_logout_all_revokes_every_refresh_session():
    session_service.register_session("u2", "j1", 60)
    session_service.register_session("u2", "j2", 60)
    session_service.register_session("other", "j3", 60)
    assert session_service.revoke_all_sessions("u2") == 2
    assert session_service.is_refresh_live("other", "j3") is True


def test_access_denylist():
    session_service.revoke_access("jti-x", None)
    assert session_service.is_access_revoked("jti-x") is True
    assert session_service.is_access_revoked("jti-y") is False


def test_cache_roundtrip_and_prefix_invalidate():
    cache_service.cache_set("analytics:overview:7", {"ok": True}, ttl_seconds=30)
    assert cache_service.cache_get("analytics:overview:7") == {"ok": True}
    cache_service.cache_set("analytics:road-risk:7", {"ok": 2}, ttl_seconds=30)
    removed = cache_service.cache_invalidate("analytics:")
    assert removed == 2
    assert cache_service.cache_get("analytics:overview:7") is None
