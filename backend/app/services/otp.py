"""
One-time-passcode service for login — stored ONLY in Redis, never in Postgres.

Guarantees:
  * 6-digit code, TTL (default 300 s), single-use.
  * Max verify attempts per challenge (default 5) — brute-force lockout.
  * Per-target request cap (default 5/hour) + resend cooldown (default 60 s).
  * Codes stored as keyed digests rather than plaintext.
  * Delivery is pluggable: provider "log" (default, dev) prints the code to the
    server log and — only outside production — echoes it as `dev_otp` in the
    API response so demos work without an SMS gateway. Provider "sms" is a
    documented stub (wire your SMS/WhatsApp gateway there).
"""
from __future__ import annotations

import hmac
import logging
import secrets
from threading import Lock
from datetime import datetime, timezone

from app.core.config import get_settings
from app.core.redis_client import get_redis
from app.services import otp_delivery

log = logging.getLogger("rakshanet.otp")
_preview_verify_lock = Lock()


class OTPError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _hash_code(target: str, code: str) -> str:
    return hmac.digest(get_settings().secret_key.encode(), f"raksha-otp-v2:{target}:{code}".encode(), "sha256").hex()


def _key(purpose: str, target: str) -> str:
    return f"otp:{purpose}:{target}"


def delivery_provider() -> str:
    return getattr(get_settings(), "otp_provider", "log")


def request_otp(target: str, purpose: str = "login") -> dict:
    settings = get_settings()
    if settings.otp_provider == "log" and (settings.is_production or not settings.seed_demo_data):
        raise OTPError("SMS delivery is not configured", 503)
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
    if settings.otp_resend_cooldown_seconds > 0 and not redis.set(
        cooldown_key, "1", ex=settings.otp_resend_cooldown_seconds, nx=True
    ):
        raise OTPError("OTP already sent — wait before requesting another", 429)

    code = f"{secrets.randbelow(1000000):06d}"
    redis.setex(_key(purpose, clean), settings.otp_ttl_seconds,
                f"{_hash_code(clean, code)}|0")  # hash|attempts

    try:
        result = otp_delivery.send_otp(clean, code, purpose, settings.otp_ttl_seconds)
    except otp_delivery.DeliveryError as exc:
        # Do not leave a live code behind if nobody received it.
        redis.delete(_key(purpose, clean), cooldown_key)
        log.warning("OTP delivery failed via %s (%s)", settings.otp_provider, type(exc).__name__)
        raise OTPError("Could not deliver the one-time code; try again or contact support", 502)
    delivered_via = f"{result.provider} ({result.channel})"

    payload = {"message": "OTP sent", "delivery": delivered_via,
               "expires_in_seconds": settings.otp_ttl_seconds}
    if result.provider == "log" and not settings.is_production:
        payload["dev_otp"] = code  # explicit dev-only channel; absent in production
    return payload


def _check_challenge(raw: str | None, target: str, code: str, max_attempts: int) -> tuple[str | None, OTPError | None]:
    if not raw:
        return None, OTPError("OTP invalid or expired", 400)
    try:
        stored_hash, attempts_s = str(raw).split("|", 1)
        attempts = int(attempts_s)
    except ValueError:
        return None, OTPError("OTP invalid — request a new one", 400)
    if attempts >= max_attempts:
        return None, OTPError("Too many attempts — OTP locked; request a new one", 429)
    if not secrets.compare_digest(stored_hash, _hash_code(target, code.strip())):
        return f"{stored_hash}|{attempts + 1}", OTPError("OTP incorrect", 400)
    return None, None


def verify_otp(target: str, code: str, purpose: str = "login") -> bool:
    from redis.exceptions import WatchError

    settings = get_settings()
    if settings.otp_provider == "log" and (settings.is_production or not settings.seed_demo_data):
        raise OTPError("SMS delivery is not configured", 503)
    redis = get_redis()
    clean = target.strip().lower()
    key = _key(purpose, clean)
    if hasattr(redis, "pipeline"):
        for _ in range(5):
            try:
                with redis.pipeline() as pipe:
                    pipe.watch(key)
                    updated, error = _check_challenge(pipe.get(key), clean, code, settings.otp_max_attempts)
                    pipe.multi()
                    if updated is None:
                        pipe.delete(key)
                    else:
                        pipe.set(key, updated, keepttl=True)
                    pipe.execute()
                if error:
                    raise error
                return True
            except WatchError:
                continue
        raise OTPError("Please try verifying again", 409)

    # In-memory fallback is for disposable development previews only.
    with _preview_verify_lock:
        updated, error = _check_challenge(redis.get(key), clean, code, settings.otp_max_attempts)
        if updated is None:
            redis.delete(key)
        else:
            ttl = redis.ttl(key)
            if ttl > 0:
                redis.setex(key, ttl, updated)
        if error:
            raise error
    return True
