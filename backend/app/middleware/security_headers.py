"""Security headers + request correlation IDs.

Applied to every response (API JSON, docs, WebSocket upgrade). The reverse proxy
(deploy/nginx) sets the same headers for the static frontend; keeping them here
too means the API is safe even when exposed directly (e.g. port 8000 in dev).

CSP for the API is strict (`default-src 'none'`) except on the Swagger/ReDoc
pages, which need the CDN scripts FastAPI loads them from.
"""
from __future__ import annotations

import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
DOCS_CSP = ("default-src 'self'; script-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; "
            "style-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; img-src 'self' data: https://fastapi.tiangolo.com; "
            "font-src 'self' https://cdn.jsdelivr.net data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
DOCS_PATHS = ("/api/docs", "/api/redoc", "/api/v1/openapi.json")


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, *, hsts: bool, hsts_max_age: int = 31536000):
        super().__init__(app)
        self.hsts = hsts
        self.hsts_max_age = hsts_max_age

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        h = response.headers
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("Referrer-Policy", "no-referrer")
        h.setdefault("Permissions-Policy", "geolocation=(self), camera=(), microphone=(), payment=()")
        h.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        h.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        h.setdefault("Cache-Control", "no-store")
        h.setdefault("Content-Security-Policy",
                     DOCS_CSP if request.url.path.startswith(DOCS_PATHS) else API_CSP)
        if self.hsts:
            h.setdefault("Strict-Transport-Security",
                         f"max-age={self.hsts_max_age}; includeSubDomains; preload")
        return response


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Propagate / mint an X-Request-ID so logs, audit rows and client errors correlate."""

    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex
        if len(rid) > 128:
            rid = rid[:128]
        request.state.request_id = rid
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        return response
