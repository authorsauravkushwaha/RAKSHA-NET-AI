"""
Server-side session control on top of stateless JWT — the JWT proves identity,
Redis decides whether the token is still allowed.

  * Every access/refresh token carries a `jti`.
  * logout()      -> current access jti added to denylist until exp; refresh jti revoked.
  * logout_all()  -> every refresh jti of the user revoked ("sign out everywhere").
  * refresh()     -> rotation: old refresh jti is revoked as the new pair is issued.
                     Presenting a revoked refresh token fails closed.

Keys:  deny:jti:<jti>            (denylist, TTL = token exp)
       sess:<user_id>:<jti>      (allowlist of live refresh sessions, TTL = refresh exp)
"""
from __future__ import annotations

import time

from app.core.redis_client import get_redis

_DENY = "deny:jti:"
_SESS = "sess:"


def register_session(user_id: str, jti: str, ttl_seconds: int) -> None:
    get_redis().setex(f"{_SESS}{user_id}:{jti}", ttl_seconds, "1")


def is_access_revoked(jti: str | None) -> bool:
    if not jti:
        return False  # legacy tokens without jti: allow (migration path), noted in docs
    return bool(get_redis().get(f"{_DENY}{jti}"))


def revoke_access(jti: str | None, exp_epoch: int | None) -> None:
    if not jti:
        return
    ttl = max(60, int(exp_epoch - time.time())) if exp_epoch else 86400
    get_redis().setex(f"{_DENY}{jti}", ttl, "1")


def is_refresh_live(user_id: str, jti: str | None) -> bool:
    if not jti:
        return True
    return bool(get_redis().get(f"{_SESS}{user_id}:{jti}"))


def revoke_refresh(user_id: str, jti: str | None) -> None:
    if jti:
        get_redis().delete(f"{_SESS}{user_id}:{jti}")


def revoke_all_sessions(user_id: str) -> int:
    redis = get_redis()
    _, keys = redis.scan(0, match=f"{_SESS}{user_id}:*")
    if keys:
        redis.delete(*keys)
    return len(keys)
