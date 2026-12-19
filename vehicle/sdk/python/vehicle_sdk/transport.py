"""Transports — how the agent reaches the cloud backend.

Two are provided: HTTPS (the backend's POST /api/v1/telemetry, simplest and most
portable) and MQTT (for brokers the fleet already runs). Both must carry the
device token as a Bearer header / MQTT username. Transports are lazy about heavy
deps so the SDK imports cleanly on minimal vehicle compute.
"""
from __future__ import annotations

import abc
import json
import time
import urllib.error
import urllib.request
from typing import Any


class Transport(abc.ABC):
    @abc.abstractmethod
    def send(self, payload: dict) -> tuple[int, Any]:
        ...

    @abc.abstractmethod
    def send_health(self, payload: dict) -> tuple[int, Any]:
        ...


class HttpsTransport(Transport):
    def __init__(self, base_url: str, token: str, timeout: float = 10.0):
        self.base = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def _post(self, path: str, payload: dict) -> tuple[int, Any]:
        data = json.dumps(payload).encode()
        req = urllib.request.Request(
            self.base + path, data=data, method="POST",
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.token}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return r.status, _maybe(r.read().decode())
        except urllib.error.HTTPError as exc:
            return exc.code, _maybe(exc.read().decode())
        except urllib.error.URLError as exc:
            return 0, {"error": str(exc.reason)}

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
        c.publish(topic, json.dumps(payload), qos=1)
        return 0, {"queued": topic}

    def send_health(self, payload: dict) -> tuple[int, Any]:
        c = self._ensure()
        topic = f"{self.prefix}/vehicles/{self.code}/health"
        c.publish(topic, json.dumps(payload), qos=1)
        return 0, {"queued": topic}


def _maybe(text: str):
    text = (text or "").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text
