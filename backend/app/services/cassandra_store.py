"""
Cassandra — append-only, high-write time-series sink for telemetry and sensor
heartbeats. Deliberately NOT the system of record: Postgres keeps relational
invariants; Cassandra holds the voluminous raw stream with TTL retention.

Activation: CASSANDRA_HOSTS=host1,host2 (requires reachable cluster). Otherwise
`mode()` returns "disabled" and the telemetry path stays Postgres-only.

CQL (created idempotently on first enable):
  CREATE KEYSPACE IF NOT EXISTS rakshanet WITH replication = {'class':'SimpleStrategy','replication_factor':1};
  CREATE TABLE IF NOT EXISTS telemetry_events (
    sensor_code text, bucket text, observed_at timestamp,
    vehicle_track_id text, speed_kmh double, raw_source text, event_type text,
    PRIMARY KEY ((sensor_code, bucket), observed_at)
  ) WITH default_time_to_live = 7776000;  -- 90 days
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from app.core.config import get_settings

log = logging.getLogger("rakshanet.cassandra")

_session = None
_initialised = False

_KEYSPACE_CQL = """
CREATE KEYSPACE IF NOT EXISTS rakshanet WITH replication = {'class':'SimpleStrategy','replication_factor':1}
"""
_TABLE_CQL = """
CREATE TABLE IF NOT EXISTS rakshanet.telemetry_events (
  sensor_code text,
  bucket text,
  observed_at timestamp,
  vehicle_track_id text,
  vehicle_type text,
  speed_kmh double,
  event_type text,
  raw_source text,
  PRIMARY KEY ((sensor_code, bucket), observed_at)
) WITH default_time_to_live = 7776000
"""
_INSERT_CQL = """
INSERT INTO rakshanet.telemetry_events
(sensor_code, bucket, observed_at, vehicle_track_id, vehicle_type, speed_kmh, event_type, raw_source)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
"""


def mode() -> str:
    return "cassandra" if get_settings().cassandra_hosts else "disabled"


def cassandra_enabled() -> bool:
    return bool(get_settings().cassandra_hosts)


def _bucket(ts: datetime) -> str:
    return ts.strftime("%Y%m%d%H")  # hourly partition bucket


def _get_session():
    global _session, _initialised
    if _session is not None:
        return _session
    settings = get_settings()
    hosts = [h.strip() for h in settings.cassandra_hosts.split(",") if h.strip()]
    from cassandra.cluster import Cluster
    cluster = Cluster(hosts, connect_timeout=3)
    _session = cluster.connect()
    if not _initialised:
        _session.execute(_KEYSPACE_CQL)
        _session.execute(_TABLE_CQL)
        _initialised = True
    return _session


def write_telemetry(event: dict) -> bool:
    """Best-effort append. Returns True when persisted to Cassandra; False when disabled."""
    if not cassandra_enabled():
        return False
    ts = event.get("observed_at") or datetime.now(timezone.utc)
    session = _get_session()
    session.execute(_INSERT_CQL, (event.get("sensor_code") or "unknown",
                                  _bucket(ts), ts,
                                  event.get("vehicle_track_id"),
                                  event.get("vehicle_type"),
                                  float(event["speed_kmh"]) if event.get("speed_kmh") is not None else None,
                                  event.get("event_type"),
                                  event.get("raw_source", "simulated")))
    return True


def describe_schema() -> dict:
    return {"enabled": cassandra_enabled(), "hosts": get_settings().cassandra_hosts or None,
            "keyspace": get_settings().cassandra_keyspace,
            "table": "telemetry_events", "ttl_seconds": 7776000}
