"""OTP delivery providers.

Each provider implements `send(target, code, purpose) -> DeliveryResult`.
Transport is httpx so the adapters are unit-testable with a mocked transport
and never import a vendor SDK. Codes are never logged by network providers.

Providers
---------
log      Development only. Code is written to the server log. Refused in production.
webhook  Generic: POST {"to", "message", "purpose", "ttl_seconds"} to OTP_WEBHOOK_URL
         with `Authorization: Bearer OTP_API_KEY` (if set). Fits most SMS/email
         gateways or an internal notification service.
msg91    MSG91 OTP API (India). https://docs.msg91.com/  (OTP_API_KEY=authkey, OTP_TEMPLATE_ID)
twilio   Twilio Programmable Messaging. OTP_API_KEY="ACCOUNT_SID:AUTH_TOKEN", OTP_SENDER_ID=from number.

Any provider failure raises DeliveryError so the caller can report "not sent"
instead of pretending the code went out.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

import httpx

from app.core.config import get_settings

log = logging.getLogger("rakshanet.otp.delivery")

_TIMEOUT = 8.0


class DeliveryError(RuntimeError):
    pass


@dataclass
class DeliveryResult:
    provider: str
    channel: str          # sms | email | log
    reference: str = ""   # provider message id when available


def _message(code: str, purpose: str, ttl_seconds: int) -> str:
    minutes = max(1, ttl_seconds // 60)
    return (f"RAKSHA-NET {purpose} code: {code}. Valid {minutes} min. "
            "Never share this code; RAKSHA-NET staff will not ask for it.")


def _client(transport: httpx.BaseTransport | None) -> httpx.Client:
    return httpx.Client(timeout=_TIMEOUT, transport=transport) if transport else httpx.Client(timeout=_TIMEOUT)


def send_otp(target: str, code: str, purpose: str, ttl_seconds: int,
             transport: httpx.BaseTransport | None = None) -> DeliveryResult:
    s = get_settings()
    provider = (s.otp_provider or "log").lower()
    channel = "email" if "@" in target else "sms"

    if provider == "log":
        if s.is_production:
            raise DeliveryError("OTP_PROVIDER=log is not allowed in production")
        log.info("OTP for %s (%s): %s  [development delivery]", target, purpose, code)
        return DeliveryResult("log", "log")

    body = _message(code, purpose, ttl_seconds)
    try:
        with _client(transport) as http:
            if provider == "webhook":
                if not s.otp_webhook_url:
                    raise DeliveryError("OTP_WEBHOOK_URL is not configured")
                headers = {"Authorization": f"Bearer {s.otp_api_key}"} if s.otp_api_key else {}
                r = http.post(s.otp_webhook_url, headers=headers,
                              json={"to": target, "channel": channel, "message": body,
                                    "purpose": purpose, "ttl_seconds": ttl_seconds})
                r.raise_for_status()
                ref = ""
                try:
                    ref = str(r.json().get("id", ""))
                except Exception:
                    pass
                return DeliveryResult("webhook", channel, ref)

            if provider == "msg91":
                if channel != "sms":
                    raise DeliveryError("MSG91 adapter delivers SMS only; use webhook for email")
                if not (s.otp_api_key and s.otp_template_id):
                    raise DeliveryError("MSG91 needs OTP_API_KEY (authkey) and OTP_TEMPLATE_ID")
                r = http.post("https://control.msg91.com/api/v5/otp",
                              params={"template_id": s.otp_template_id,
                                      "mobile": target.lstrip("+"), "otp": code,
                                      "otp_expiry": max(1, ttl_seconds // 60)},
                              headers={"authkey": s.otp_api_key})
                r.raise_for_status()
                data = r.json()
                if data.get("type") != "success":
                    raise DeliveryError(f"MSG91 rejected the message: {data.get('message', data)}")
                return DeliveryResult("msg91", "sms", str(data.get("request_id", "")))

            if provider == "twilio":
                if channel != "sms":
                    raise DeliveryError("Twilio adapter delivers SMS only; use webhook for email")
                if ":" not in s.otp_api_key or not s.otp_sender_id:
                    raise DeliveryError("Twilio needs OTP_API_KEY='SID:TOKEN' and OTP_SENDER_ID")
                sid, token = s.otp_api_key.split(":", 1)
                r = http.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
                              auth=(sid, token),
                              data={"To": target, "From": s.otp_sender_id, "Body": body})
                r.raise_for_status()
                return DeliveryResult("twilio", "sms", str(r.json().get("sid", "")))
    except httpx.HTTPError as exc:
        raise DeliveryError(f"{provider} delivery failed: {exc.__class__.__name__}") from exc

    raise DeliveryError(f"Unknown OTP_PROVIDER '{provider}'")
