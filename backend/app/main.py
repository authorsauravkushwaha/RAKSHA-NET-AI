"""RAKSHA-NET AI — FastAPI application entrypoint."""
from __future__ import annotations

import logging
import os
from pathlib import Path

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.staticfiles import StaticFiles

from app.core.config import get_settings
from app.middleware import GlobalRateLimitMiddleware, RequestIdMiddleware, SecurityHeadersMiddleware
from app.core.database import Base, SessionLocal, engine
from app.api import (admin, ambulances, analytics, auth, emergency, evidence, field_reports, hospitals,
                     incidents, near_miss, risk, roads, search, sensors, simulation,
                     alerts, users, ws)
from app.services.seed import bootstrap_admin, seed_all, seed_roles

settings = get_settings()
logging.basicConfig(level=settings.log_level,
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
# Provider request URLs can contain destination numbers and codes.
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("rakshanet")
settings.validate_production()

@asynccontextmanager
async def lifespan(_: FastAPI):
    # Dev/test convenience only. In production the schema authority is Alembic
    # (`alembic upgrade head` runs before uvicorn — see deploy/docker-compose.yml).
    if not settings.is_production:
        Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_roles(db)
        if settings.seed_demo_data:
            seed_all(db)
            log.warning("DEMO DATASET SEEDED — known-password demo accounts exist in this database. "
                        "Set SEED_DEMO_DATA=false for any real deployment.")
        if settings.bootstrap_admin_email and settings.bootstrap_admin_password:
            if bootstrap_admin(db, settings.bootstrap_admin_email, settings.bootstrap_admin_password):
                log.warning("Bootstrap SYSTEM_ADMIN created for %s — rotate the password after first login.",
                            settings.bootstrap_admin_email)
    finally:
        db.close()
    yield


app = FastAPI(
    title="RAKSHA-NET AI — Predictive Road Intelligence API",
    version="1.0.0",
    description=(
        "Integrated safety platform connecting pre-crash prediction (RoadSense / RiskCast / "
        "Near-Miss Memory) with post-crash response (ImpactGuard / LifeBridge). "
        "**All demonstration data is simulated** and labelled as such. "
        "This system is decision support only — it never contacts emergency services."
    ),
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/v1/openapi.json",
    lifespan=lifespan,
)

# Order: outermost first. Request-ID -> security headers -> rate limit -> CORS -> app.
app.add_middleware(RequestIdMiddleware)
app.add_middleware(SecurityHeadersMiddleware, hsts=settings.hsts_enabled)
app.add_middleware(GlobalRateLimitMiddleware,
                   default_per_minute=settings.rate_limit_per_minute,
                   auth_per_minute=settings.rate_limit_auth_per_minute,
                   telemetry_per_minute=settings.rate_limit_telemetry_per_minute,
                   trusted_proxies=settings.trusted_proxy_list)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    expose_headers=["X-Request-ID", "RateLimit-Limit", "RateLimit-Remaining", "Retry-After"],
)


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={
        "detail": "Validation failed",
        "errors": [{"loc": list(e.get("loc", [])), "msg": e.get("msg", ""), "type": e.get("type", "")}
                   for e in exc.errors()],
    })


@app.exception_handler(Exception)
async def unhandled_handler(request: Request, exc: Exception):
    rid = getattr(request.state, "request_id", "")
    log.exception("unhandled error request_id=%s", rid)
    return JSONResponse(status_code=500, content={"detail": "Internal server error", "request_id": rid})


API_PREFIX = "/api/v1"
for module in (auth, roads, sensors, risk, near_miss, incidents, ambulances,
               hospitals, emergency, analytics, simulation, alerts, users, admin,
               search, evidence, field_reports, ws):
    app.include_router(module.router, prefix=API_PREFIX)


class FrontendFiles(StaticFiles):
    async def get_response(self, path, scope):
        # An unknown API path must stay a JSON 404, not become a frontend route.
        if path == "api" or path.startswith("api/"):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404 or Path(path).suffix or path.startswith("assets/"):
                raise
            if "text/html" not in dict(scope.get("headers", [])).get(b"accept", b"").decode():
                raise
            return FileResponse(Path(self.directory) / "index.html", headers={"Cache-Control": "no-cache"})


frontend_dist = os.getenv("FRONTEND_DIST")
if frontend_dist:
    if not (Path(frontend_dist) / "index.html").is_file():
        raise RuntimeError("FRONTEND_DIST does not contain a built index.html")
    app.mount("/", FrontendFiles(directory=frontend_dist, html=True), name="frontend")
else:
    @app.get("/")
    def root():
        return {"service": settings.app_name,
                "docs": "/api/docs",
                "health": f"{API_PREFIX}/health",
                "openapi": "/api/v1/openapi.json",
                "mode": "demonstration — all sample data is simulated"}
