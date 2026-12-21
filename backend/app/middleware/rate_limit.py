"""Global per-client rate limit (fixed window, Redis-backed).

* Keyed by client IP (X-Forwarded-For is honoured only when the request came
  through a trusted proxy, otherwise the socket address is used).
* Separate, tighter budget for unauthenticated auth endpoints and for telemetry
  ingest (the two abuse surfaces that matter most for a roadside system).
* Development: if Redis is unreachable we fail open and log once.
  Production: Redis is mandatory (get_redis raises), so the limiter is always active.

Returned headers follow the IETF draft: RateLimit-Limit / RateLimit-Remaining / Retry-After.
"""
from __future__ import annotations

import ipaddress
import logging
import time

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.redis_client import RedisUnavailable, get_redis

log = logging.getLogger("rakshanet.ratelimit")

_WINDOW = 60
_EXEMPT = ("/api/v1/health", "/api/v1/ws/")


class GlobalRateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, *, default_per_minute: int, auth_per_minute: int,
                 telemetry_per_minute: int, trusted_proxies: tuple[str, ...] = ()):
        super().__init__(app)
        self.default = default_per_minute
        self.auth = auth_per_minute
        self.telemetry = telemetry_per_minute
        self.trusted = []
        for p in trusted_proxies:
            try:
                self.trusted.append(ipaddress.ip_network(p, strict=False))
            except ValueError:
                log.warning("Ignoring invalid TRUSTED_PROXIES entry %r", p)
        self._warned = False

    def _is_trusted(self, peer: str) -> bool:
        try:
            ip = ipaddress.ip_address(peer)
        except ValueError:
            return False
        return any(ip in net for net in self.trusted)

    def _client_key(self, request: Request) -> str:
        peer = request.client.host if request.client else "unknown"
        if self._is_trusted(peer):
            fwd = request.headers.get("x-forwarded-for")
            if fwd:
                return fwd.split(",")[0].strip()
        return peer

    def _budget(self, path: str) -> tuple[str, int]:
        if path == "/api/v1/field-reports":
            return "field-intake", 8
        if path.startswith("/api/v1/auth/"):
            return "auth", self.auth
        if path.startswith("/api/v1/telemetry"):
            return "telemetry", self.telemetry
        return "default", self.default

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path.startswith(_EXEMPT) or request.method == "OPTIONS":
            return await call_next(request)
        scope, limit = self._budget(path)
        if limit <= 0:  # disabled via config
            return await call_next(request)
        window = int(time.time() // _WINDOW)
        key = f"rl:{scope}:{self._client_key(request)}:{window}"
        try:
            redis = get_redis()
            n = int(redis.incr(key))
            if n == 1:
                redis.expire(key, _WINDOW)
        except RedisUnavailable:
            if not self._warned:
                log.warning("Rate limiter disabled: Redis unavailable (development fail-open)")
                self._warned = True
            return await call_next(request)
        remaining = max(0, limit - n)
        if n > limit:
            retry = _WINDOW - int(time.time() % _WINDOW)
            return JSONResponse(status_code=429,
                                content={"detail": "Rate limit exceeded — slow down",
                                         "scope": scope, "retry_after_seconds": retry},
                                headers={"Retry-After": str(retry), "RateLimit-Limit": str(limit),
                                         "RateLimit-Remaining": "0"})
        response = await call_next(request)
        response.headers["RateLimit-Limit"] = str(limit)
        response.headers["RateLimit-Remaining"] = str(remaining)
        return response
