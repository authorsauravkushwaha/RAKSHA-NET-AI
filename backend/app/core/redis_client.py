"""
Redis access layer — single source of truth for OTP storage, sessions,
rate limiting and cache-aside analytics.

Behaviour:
  * `REDIS_URL` set and reachable  -> real Redis (redis-py), production path.
  * Not set / unreachable + ENVIRONMENT != production -> explicit in-memory
    shim (process-local, NOT shared across replicas) with a loud warning.
    Honest: the shim exists so the demo boots without Redis; it is never
    silently used in production (raises instead).
  * ENVIRONMENT=production without a reachable Redis -> RuntimeError.

No method fails silently: connection problems raise RedisUnavailable.
"""
from __future__ import annotations

import logging
import time
from typing import Any

log = logging.getLogger("rakshanet.redis")


class RedisUnavailable(RuntimeError):
    pass


class InMemoryRedis:
    """Process-local shim implementing the subset of Redis we use (get/set/setex/
    incr/expire/ttl/delete/scan/sadd/srem/smembers). Dev/test only."""

    def __init__(self) -> None:
        self._data: dict[str, tuple[Any, float | None]] = {}
        self._sets: dict[str, set[str]] = {}
        log.warning("REDIS_FALLBACK: using in-memory shim — OTP/sessions/cache are process-local "
                    "and lost on restart. Set REDIS_URL for real behaviour.")

    def _expired(self, item) -> bool:
        _, exp = item
        return exp is not None and time.time() >= exp

    def _get(self, key: str):
        item = self._data.get(key)
        if item and self._expired(item):
            self._data.pop(key, None)
            return None
        return item

    def get(self, key: str):
        item = self._get(key)
        return None if item is None else item[0]

    def set(self, key: str, value: Any, ex: int | None = None, nx: bool = False) -> bool:
        if nx and self._get(key) is not None:
            return False
        self._data[key] = (str(value), time.time() + ex if ex else None)
        return True

    def setex(self, key: str, ttl: int, value: Any) -> bool:
        return self.set(key, value, ex=ttl)

    def incr(self, key: str) -> int:
        item = self._get(key)
        n = int(item[0]) + 1 if item else 1
        exp = item[1] if item else None
        self._data[key] = (str(n), exp)
        return n

    def expire(self, key: str, ttl: int) -> bool:
        item = self._get(key)
        if item is None:
            return False
        self._data[key] = (item[0], time.time() + ttl)
        return True

    def ttl(self, key: str) -> int:
        item = self._get(key)
        if item is None:
            return -2
        if item[1] is None:
            return -1
        return max(0, int(item[1] - time.time()))

    def delete(self, *keys: str) -> int:
        n = 0
        for k in keys:
            if self._data.pop(k, None) is not None:
                n += 1
            if self._sets.pop(k, None) is not None:
                n += 1
        return n

    def sadd(self, key: str, *members: str) -> int:
        s = self._sets.setdefault(key, set())
        before = len(s)
        s.update(str(m) for m in members)
        return len(s) - before

    def smembers(self, key: str) -> set[str]:
        return set(self._sets.get(key, set()))

    def srem(self, key: str, *members: str) -> int:
        s = self._sets.get(key)
        if not s:
            return 0
        before = len(s)
        s.difference_update(str(m) for m in members)
        return before - len(s)

    def scan(self, cursor: int = 0, match: str | None = None, count: int = 100):
        import fnmatch
        keys = [k for k in list(self._data) + list(self._sets) if match is None or fnmatch.fnmatch(k, match)]
        return 0, keys

    def ping(self) -> bool:
        return True


_client = None
_shim: InMemoryRedis | None = None


def get_redis():
    """Return a live Redis client (real or dev shim). Raises RedisUnavailable in production."""
    global _client, _shim
    if _client is not None:
        return _client

    from app.core.config import get_settings
    settings = get_settings()

    if settings.redis_url:
        try:
            import redis
            client = redis.Redis.from_url(settings.redis_url, socket_timeout=1.5,
                                          socket_connect_timeout=1.5, decode_responses=True)
            client.ping()
            _client = client
            log.info("Redis connected (%s)", settings.redis_url.split("@")[-1])
            return _client
        except Exception as exc:
            if settings.is_production:
                raise RedisUnavailable(f"REDIS_URL configured but unreachable: {exc}") from exc
            log.warning("Redis unreachable (%s) — falling back to in-memory shim (dev only)", exc)
    elif settings.is_production:
        raise RedisUnavailable("REDIS_URL is required in production (OTP, sessions, rate limiting, cache)")

    if _shim is None:
        _shim = InMemoryRedis()
    _client = _shim
    return _client


def redis_mode() -> str:
    try:
        client = get_redis()
    except RedisUnavailable:
        return "unavailable"
    return "memory-shim" if isinstance(client, InMemoryRedis) else "redis"
