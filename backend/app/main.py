"""RAKSHA-NET AI — FastAPI application entrypoint."""
from __future__ import annotations

import logging

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.api import (admin, ambulances, analytics, auth, emergency, evidence, hospitals,
                     incidents, near_miss, risk, roads, search, sensors, simulation,
                     alerts, users, ws)
from app.services.seed import seed_all

settings = get_settings()
logging.basicConfig(level=settings.log_level,
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("rakshanet")
settings.validate_production()

@asynccontextmanager
async def lifespan(_: FastAPI):
    # Dev convenience: create tables if absent. Production deployments must run Alembic migrations.
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_all(db)
        log.info("Seed baseline applied (idempotent). Demo accounts documented in README.")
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

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={
        "detail": "Validation failed",
        "errors": [{"loc": list(e.get("loc", [])), "msg": e.get("msg", ""), "type": e.get("type", "")}
                   for e in exc.errors()],
    })


@app.exception_handler(Exception)
async def unhandled_handler(_: Request, exc: Exception):
    log.exception("unhandled error")
    return JSONResponse(status_code=500, content={"detail": "Internal server error — see server logs"})


API_PREFIX = "/api/v1"
for module in (auth, roads, sensors, risk, near_miss, incidents, ambulances,
               hospitals, emergency, analytics, simulation, alerts, users, admin,
               search, evidence, ws):
    app.include_router(module.router, prefix=API_PREFIX)


@app.get("/")
def root():
    return {"service": settings.app_name,
            "docs": "/api/docs",
            "health": f"{API_PREFIX}/health",
            "openapi": "/api/v1/openapi.json",
            "mode": "demonstration — all sample data is simulated"}
