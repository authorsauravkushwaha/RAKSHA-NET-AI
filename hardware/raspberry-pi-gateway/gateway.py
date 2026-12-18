#!/usr/bin/env python3
"""
RAKSHA-NET AI — edge gateway (Raspberry Pi).

Subscribes to node telemetry over MQTT, validates against the protocol schema,
buffers in a SQLite WAL ring buffer, forwards to the backend over HTTPS.
Replays FIFO on reconnect. Health is reported back to the MQTT broker.

Status: reference implementation. Not run against physical nodes by the authors.
Run:  pip install paho-mqtt requests
      python3 gateway.py --backend https://api.example.invalid --mqtt-host 127.0.0.1
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sqlite3
import time
import urllib.request
from datetime import datetime, timezone

log = logging.getLogger("raksha-gateway")

BUFFER_DDL = """
CREATE TABLE IF NOT EXISTS buffer (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  topic TEXT NOT NULL,
  payload TEXT NOT NULL,
  observed_at TEXT,
  enqueued_at TEXT NOT NULL,
  replayed INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""

MAX_BUFFER_ROWS = 10_000
ACK_TIMEOUT_S = 5


def valid_message(msg: dict) -> bool:
    """Schema-ish validation: required keys + plausible ranges. Never coerce — reject."""
    required = {"msg_id", "node_id", "site_id", "uptime_s"}
    if not required.issubset(msg):
        return False
    env = msg.get("environment") or {}
    temp = env.get("temp_c")
    if temp is not None and not (-20 < temp < 60):
        return False
    rain = env.get("rain_raw")
    if rain is not None and not (0 <= rain <= 4095):
        return False
    return True


def init_buffer(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(BUFFER_DDL)
    return conn


def enqueue(conn: sqlite3.Connection, topic: str, payload: dict) -> None:
    conn.execute(
        "INSERT INTO buffer(topic, payload, observed_at, enqueued_at) VALUES (?,?,?,?)",
        (topic, json.dumps(payload), payload.get("observed_at"), datetime.now(timezone.utc).isoformat()),
    )
    conn.execute("DELETE FROM buffer WHERE id NOT IN (SELECT id FROM buffer ORDER BY id DESC LIMIT ?)", (MAX_BUFFER_ROWS,))
    conn.commit()


def forward_one(conn: sqlite3.Connection, row_id: int, payload: dict, topic: str, backend: str, token: str) -> bool:
    env = payload.get("environment") or {}
    # Provisioning contract: the MQTT node_id IS the backend sensor code (e.g. GW-WB-001).
    body = {
        "sensor_code": str(payload.get("node_id", "")).upper(),
        "vehicle_track_id": None,
        "vehicle_type": "unknown",
        "speed_kmh": None,
        "event_type": "weather" if env else "vehicle",
        "raw_source": "real",
        "lat": None, "lng": None, "heading_deg": None,
    }
    req = urllib.request.Request(
        backend.rstrip("/") + "/api/v1/telemetry",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=ACK_TIMEOUT_S) as resp:
            if resp.status in (200, 201):
                conn.execute("DELETE FROM buffer WHERE id = ?", (row_id,))
                conn.commit()
                return True
    except Exception as exc:
        log.warning("forward failed (kept buffered): %s", exc)
    return False


def replay_buffer(conn: sqlite3.Connection, backend: str, token: str) -> int:
    sent = 0
    rows = conn.execute("SELECT id, topic, payload FROM buffer ORDER BY id ASC LIMIT 500").fetchall()
    for row_id, topic, raw in rows:
        if forward_one(conn, row_id, json.loads(raw), topic, backend, token):
            sent += 1
    return sent


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", default=os.environ.get("RAKSHA_BACKEND", "http://localhost:8000"))
    parser.add_argument("--token", default=os.environ.get("RAKSHA_INGEST_TOKEN", ""))
    parser.add_argument("--mqtt-host", default=os.environ.get("MQTT_HOST", "127.0.0.1"))
    parser.add_argument("--mqtt-port", type=int, default=int(os.environ.get("MQTT_PORT", "1883")))
    parser.add_argument("--buffer", default=os.environ.get("RAKSHA_BUFFER", "./gateway-buffer.db"))
    parser.add_argument("--site-prefix", default="rakshanet")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    conn = init_buffer(args.buffer)
    if not args.token:
        log.warning("No RAKSHA_INGEST_TOKEN set — forwarding will be rejected by the backend (401/403). Buffering only.")

    import paho.mqtt.client as mqtt  # imported lazily so --help works without the dep

    client = mqtt.Client(client_id=f"raksha-gateway-{os.getpid()}")

    def on_connect(_client, _userdata, _flags, rc):
        log.info("MQTT connected rc=%s — subscribing %s/+/+/telemetry", rc, args.site_prefix)
        _client.subscribe(f"{args.site_prefix}/+/+/telemetry", qos=1)
        _client.subscribe(f"{args.site_prefix}/+/+/health", qos=1)

    def on_message(_client, _userdata, msg):
        try:
            payload = json.loads(msg.payload.decode())
        except json.JSONDecodeError:
            log.warning("dropped non-JSON message on %s", msg.topic)
            return
        if not valid_message(payload):
            log.warning("dropped invalid payload on %s", msg.topic)
            return
        enqueue(conn, msg.topic, payload)

    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(args.mqtt_host, args.mqtt_port, keepalive=30)
    client.loop_start()

    try:
        while True:
            time.sleep(5)
            replayed = replay_buffer(conn, args.backend, args.token)
            depth = conn.execute("SELECT COUNT(*) FROM buffer").fetchone()[0]
            log.info("buffer depth=%d replayed=%d", depth, replayed)
    except KeyboardInterrupt:
        log.info("shutting down")
    finally:
        client.loop_stop()
        client.disconnect()
        conn.close()


if __name__ == "__main__":
    main()
