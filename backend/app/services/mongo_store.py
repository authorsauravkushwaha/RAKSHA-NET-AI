"""
MongoDB — flexible document store for data that is awkward relational:

  * evidence_blobs   — unstructured evidence (CV frame metadata, sensor dumps,
                       operator notes with attachments) tied to an incident.
  * event_blobs      — raw payloads captured by the simulation engine/replay.
  * audit_exports    — materialised audit exports (CSV/JSON) requested by admins.

Postgres remains the system of record for structured entities and invariants.
Mongo is additive: if unreachable, callers degrade (evidence is still written to
Postgres IncidentEvidence; Mongo misses only the heavy blob) and log a warning —
never silently swallowed when ENVIRONMENT=production (caller decides policy).

Tests use mongomock (in-memory Mongo) — labelled in output; production uses MONGO_URL.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from app.core.config import get_settings

log = logging.getLogger("rakshanet.mongo")

_client = None


def mongo_available() -> bool:
    try:
        db = _db()
        if db is None:
            return False
        db.client.admin.command("ping")
        return True
    except Exception:
        return False


def mode() -> str:
    settings = get_settings()
    return "mongodb" if settings.mongo_url else "disabled"


def _db():
    global _client
    settings = get_settings()
    if not settings.mongo_url:
        return None
    if _client is None:
        from pymongo import MongoClient
        _client = MongoClient(settings.mongo_url, serverSelectionTimeoutMS=1500)
    return _client[settings.mongo_db]


def ping_report() -> dict:
    settings = get_settings()
    if not settings.mongo_url:
        return {"enabled": False, "reason": "MONGO_URL not set"}
    return {"enabled": True, "ok": mongo_available(), "db": settings.mongo_db}


def store_evidence_blob(incident_id: str, kind: str, blob: dict[str, Any], recorded_by: str) -> str | None:
    db = _db()
    if db is None:
        log.info("MONGO_URL unset — evidence blob kept only in Postgres IncidentEvidence")
        return None
    doc = {"incident_id": incident_id, "kind": kind, "blob": blob,
           "recorded_by": recorded_by, "raw_source": blob.get("raw_source", "uploaded"),
           "created_at": datetime.now(timezone.utc)}
    result = db["evidence_blobs"].insert_one(doc)
    return str(result.inserted_id)


def list_evidence_blobs(incident_id: str) -> list[dict[str, Any]]:
    db = _db()
    if db is None:
        return []
    out = []
    for doc in db["evidence_blobs"].find({"incident_id": incident_id}).sort("created_at", -1).limit(50):
        doc["_id"] = str(doc["_id"])
        out.append(doc)
    return out


def store_event_blob(scenario: str, payload: dict[str, Any]) -> str | None:
    db = _db()
    if db is None:
        return None
    result = db["event_blobs"].insert_one({"scenario": scenario, "payload": payload,
                                           "created_at": datetime.now(timezone.utc)})
    return str(result.inserted_id)
