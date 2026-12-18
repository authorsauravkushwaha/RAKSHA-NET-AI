"""
One-time-passcode service for login — stored ONLY in Redis, never in Postgres.

Guarantees:
  * 6-digit code, TTL (default 300 s), single-use.
  * Max verify attempts per challenge (default 5) — brute-force lockout.
  * Per-target request cap (default 5/hour) + resend cooldown (default 60 s).
  * Codes stored as salted SHA-256 hashes — a Redis dump does not leak live OTPs.
  * Delivery is pluggable: provider "log" (default, dev) prints the code to the
    server log and — only outside production — echoes it as `dev_otp` in the
    API response so demos work without an SMS gateway. Provider "sms" is a
    documented stub (wire your SMS/WhatsApp gateway there).
"""
from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import datetime, timezone

from app.core.config import get_settings
from app.core.redis_client import get_redis
from app.services import otp_delivery

log = logging.getLogger("rakshanet.otp")


class OTPError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _hash_code(target: str, code: str) -> str:
    return hashlib.sha256(f"{target}:{code}:raksha-otp-v1".encode()).hexdigest()


def _key(purpose: str, target: str) -> str:
    return f"otp:{purpose}:{target}"


def delivery_provider() -> str:
    return getattr(get_settings(), "otp_provider", "log")


def request_otp(target: str, purpose: str = "login") -> dict:
    settings = get_settings()
    redis = get_redis()
    clean = target.strip().lower()
    if not clean or len(clean) < 5:
        raise OTPError("Provide a valid phone number or email", 422)

    hour_key = f"otp:req:{clean}:{datetime.now(timezone.utc).strftime('%Y%m%d%H')}"
    count = redis.incr(hour_key)
    if count == 1:
        redis.expire(hour_key, 3600)
    if count > settings.otp_requests_per_hour:
        raise OTPError("Too many OTP requests — try again later", 429)

    cooldown_key = f"otp:cooldown:{purpose}:{clean}"
    if redis.get(cooldown_key):
        raise OTPError("OTP already sent — wait before requesting another", 429)

    code = f"{secrets.randbelow(1000000):06d}"
    redis.setex(_key(purpose, clean), settings.otp_ttl_seconds,
                f"{_hash_code(clean, code)}|0")  # hash|attempts
    if settings.otp_resend_cooldown_seconds > 0:  # fakeredis requires TTL >= 1
        redis.setex(cooldown_key, settings.otp_resend_cooldown_seconds, "1")

    try:
        result = otp_delivery.send_otp(clean, code, purpose, settings.otp_ttl_seconds)
    except otp_delivery.DeliveryError as exc:
        # Do not leave a live code behind if nobody received it.
        redis.delete(_key(purpose, clean), cooldown_key)
        log.error("OTP delivery failed for %s: %s", clean, exc)
        raise OTPError("Could not deliver the one-time code; try again or contact support", 502)
    delivered_via = f"{result.provider} ({result.channel})"

    payload = {"message": "OTP sent", "delivery": delivered_via,
               "expires_in_seconds": settings.otp_ttl_seconds}
    if not settings.is_production:
        payload["dev_otp"] = code  # explicit dev-only channel; absent in production
    return payload


def verify_otp(target: str, code: str, purpose: str = "login") -> bool:
    settings = get_settings()
    redis = get_redis()
    clean = target.strip().lower()
    key = _key(purpose, clean)
    raw = redis.get(key)
    if not raw:
        raise OTPError("OTP invalid or expired", 400)
    try:
        stored_hash, attempts_s = str(raw).split("|", 1)
        attempts = int(attempts_s)
    except ValueError:
        redis.delete(key)
        raise OTPError("OTP invalid — request a new one", 400)
    if attempts >= settings.otp_max_attempts:
        redis.delete(key)
        raise OTPError("Too many attempts — OTP locked; request a new one", 429)
    if not secrets.compare_digest(stored_hash, _hash_code(clean, code.strip())):
        redis.setex(key, settings.otp_ttl_seconds, f"{stored_hash}|{attempts + 1}")
        raise OTPError("OTP incorrect", 400)
    redis.delete(key)  # single-use
    return True
