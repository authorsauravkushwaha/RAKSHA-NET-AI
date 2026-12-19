"""Idempotency keys for state-creating endpoints.

A client that retries ``POST /incidents`` after a timeout must not create a
second incident. Callers pass an ``Idempotency-Key`` header; the first response
is cached and replayed for the same key + request fingerprint. A different body
under the same key is rejected (422) instead of silently returning stale data.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import IdempotencyKey

RETENTION = timedelta(hours=24)


class IdempotencyConflict(Exception):
    """Same key, different request body."""


def fingerprint(body) -> str:
    if hasattr(body, "model_dump"):
        body = body.model_dump(mode="json")
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()


def lookup(db: Session, endpoint: str, key: str | None, body) -> dict | None:
    """Return a cached response body for a replayed request, or None."""
    if not key:
        return None
    row = db.query(IdempotencyKey).filter_by(endpoint=endpoint, key=key).first()
    if row is None:
        return None
    if row.created_at is not None:
        created = row.created_at if row.created_at.tzinfo else row.created_at.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - created > RETENTION:
            db.delete(row)
            db.commit()
            return None
    if row.request_hash and row.request_hash != fingerprint(body):
        raise IdempotencyConflict(
            "Idempotency-Key was already used with a different request body")
    try:
        cached = json.loads(row.response_json or "{}")
    except json.JSONDecodeError:
        return None
    cached["idempotent_replay"] = True
    return cached


def record(db: Session, endpoint: str, key: str | None, body, response: dict,
           status: int = 200) -> None:
    if not key:
        return
    db.add(IdempotencyKey(endpoint=endpoint, key=key, request_hash=fingerprint(body),
                          response_json=json.dumps(response, default=str),
                          response_status=status))
    db.flush()


def prune(db: Session) -> int:
    cutoff = datetime.now(timezone.utc) - RETENTION
    removed = db.query(IdempotencyKey).filter(IdempotencyKey.created_at < cutoff).delete()
    db.commit()
    return int(removed or 0)
