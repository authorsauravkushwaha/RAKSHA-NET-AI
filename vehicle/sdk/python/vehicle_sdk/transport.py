"""Transports — how the agent reaches the cloud backend.

Two are provided: HTTPS (the backend's POST /api/v1/telemetry, simplest and most
portable) and MQTT (for brokers the fleet already runs). Enrolled vehicles send X-Device-Secret over HTTPS. The legacy MQTT reference
is separate from scoped enrollment. Dependencies are loaded lazily.
"""
from __future__ import annotations

import abc
import http.client
import json
import urllib.error
import urllib.request
from urllib.parse import urlsplit
from typing import Any


class Transport(abc.ABC):
    @abc.abstractmethod
    def send(self, payload: dict) -> tuple[int, Any]:
        ...

    @abc.abstractmethod
    def send_health(self, payload: dict) -> tuple[int, Any]:
        ...


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def require_secure_endpoint(base_url: str) -> None:
    url = urlsplit(base_url)
    local_http = url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"}
    if not (url.scheme == "https" or local_http) or not url.hostname or (
        url.username is not None or url.password is not None or url.query or url.fragment
    ):
        raise ValueError("Backend must be HTTPS (HTTP is allowed only on loopback for local testing)")


class HttpsTransport(Transport):
    def __init__(self, base_url: str, token: str, timeout: float = 10.0, *, device_secret: str = ""):
        require_secure_endpoint(base_url)
        self.base = base_url.rstrip("/")
        self.timeout = timeout
        self.headers = {"Content-Type": "application/json"}
        if token:
            self.headers["Authorization"] = f"Bearer {token}"
        if device_secret:
            self.headers["X-Device-Secret"] = device_secret
        self.opener = urllib.request.build_opener(_NoRedirect())

    def _post(self, path: str, payload: dict) -> tuple[int, Any]:
        data = json.dumps(payload, allow_nan=False).encode()
        req = urllib.request.Request(self.base + path, data=data, method="POST", headers=self.headers)
        try:
            with self.opener.open(req, timeout=self.timeout) as r:
                return r.status, _maybe(r.read(65536).decode(errors="replace"))
        except urllib.error.HTTPError as exc:
            try:
                try:
                    return exc.code, _maybe(exc.read(65536).decode(errors="replace"))
                except (OSError, http.client.HTTPException):
                    return exc.code, None
            finally:
                exc.close()
        except (OSError, http.client.HTTPException):
            return 0, {"error": "network unavailable"}

    def send(self, payload: dict) -> tuple[int, Any]:
        return self._post("/telemetry", payload)

    def send_health(self, payload: dict) -> tuple[int, Any]:
        return self._post("/sensors/heartbeat", payload)


class MqttTransport(Transport):
    def __init__(self, host: str, port: int, topic_prefix: str, sensor_code: str, token: str):
        self.host, self.port, self.prefix, self.code, self.token = host, port, topic_prefix, sensor_code, token
        self._client = None

    def _ensure(self):
        if self._client is not None:
            return self._client
        import paho.mqtt.client as mqtt  # lazy
        c = mqtt.Client()
        c.username_pw_set(self.code, self.token)
        c.connect(self.host, self.port, keepalive=30)
        c.loop_start()
        self._client = c
        return c

    def send(self, payload: dict) -> tuple[int, Any]:
        c = self._ensure()
        topic = f"{self.prefix}/vehicles/{self.code}/telemetry"
        result = c.publish(topic, json.dumps(payload), qos=1)
        if result.rc == 0:
            try:
                result.wait_for_publish(timeout=2.0)
            except (RuntimeError, ValueError):
                pass
        return (202 if c.is_connected() and result.rc == 0 and result.is_published() else 0), {"queued": topic}

    def send_health(self, payload: dict) -> tuple[int, Any]:
        c = self._ensure()
        topic = f"{self.prefix}/vehicles/{self.code}/health"
        result = c.publish(topic, json.dumps(payload), qos=1)
        if result.rc == 0:
            try:
                result.wait_for_publish(timeout=2.0)
            except (RuntimeError, ValueError):
                pass
        return (202 if c.is_connected() and result.rc == 0 and result.is_published() else 0), {"queued": topic}


def _maybe(text: str):
    text = (text or "").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text
