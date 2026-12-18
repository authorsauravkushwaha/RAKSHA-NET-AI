"""Cache-aside helper backed by Redis. Intended for expensive read endpoints
(analytics overview, hotspot lists). Writers are responsible for proactive
invalidation; TTL is the safety net."""
from __future__ import annotations

import json
import logging
from typing import Any

from app.core.redis_client import get_redis

log = logging.getLogger("rakshanet.cache")


def cache_get(key: str) -> Any | None:
    raw = get_redis().get(f"cache:{key}")
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return None


def cache_set(key: str, value: Any, ttl_seconds: int = 30) -> None:
    get_redis().setex(f"cache:{key}", ttl_seconds, json.dumps(value, default=str))


def cache_invalidate(*prefixes: str) -> int:
    redis = get_redis()
    removed = 0
    for prefix in prefixes:
        _, keys = redis.scan(0, match=f"cache:{prefix}*")
        if keys:
            removed += redis.delete(*keys)
    return removed
