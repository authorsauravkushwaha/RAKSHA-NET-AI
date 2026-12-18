# Development Status — RAKSHA-NET AI · 2026-12-18
**Branch:** `arena/ca5739a8-raksha-net-ai` (from `9de0f95` on `main`)
**Overall:** Working v1.0.0 demo. Backend + frontend tests green. Not production-hardened (see gaps).

## Completed & verified
| Area | Status | Evidence |
|---|---|---|
| Backend API (FastAPI, auth, RBAC, telemetry, risk, near-miss, incidents, emergency, analytics, WS, simulation, admin) | ✅ Done | 31/31 pytest; OpenAPI 56 paths; Alembic head `a5660864545e` |
| Deterministic RiskCast baseline (factor-labelled RF-like scoring) | ✅ Done | `backend/app/services/risk_engine.py`; `/risk/evaluate` unit-tested |
| Crash state machine (dual-signal verify, false-alarm audit) | ✅ Done | `crash_detection.py` + tests; API verify/reject exercised |
| LifeBridge suitability + ETA (OSRM live or labelled fallback-haversine) | ✅ Done | `/emergency/recommend`, `/tracking` tested live — ETA 1.42 min / 3.0 km fallback route |
| Simulation engine (8 scenarios, reset safe) | ✅ Done | Reset fixed (FK-safe delete order); scenarios re-run clean |
| Frontend (React+Vite+TS): 18 pages incl. Emergency Console + Driver PWA | ✅ Done | `npm run build` OK; 13/13 vitest |
| Hardware package (ESP32 firmware, Pi gateway, MQTT protocol, BOM, wiring, safety) | ✅ Docs/code written | **Not flashed/tested on devices** |
| RiskCast experiment pipeline | ✅ Done | `ai-engine/training/train_risk_model.py`; F1 0.88 on synthetic holdout; model card written |
| Docs: PRD, demo script, privacy, safety, country profiles, incident-response, OpenAPI ref, data provenance | ✅ Done | `docs/` |
| Docker Compose (postgres, redis, mongo, cassandra, elasticsearch, neo4j, backend, frontend) | ✅ Written + YAML-validated | **Not executed** (Docker unavailable in sandbox) |
| Redis auth tier (OTP, sessions+rotation, rate limit, cache) | ✅ Done | fakeredis tests + live HTTP verification: OTP issue/verify, logout revokes access & refresh, cache hit on 2nd analytics call |
| Global typo-tolerant search | ✅ Done | `/api/v1/search` — ES-gated; live fallback returned related hits for "Kharagpoor" |
| Push-reveal loading UX (Reveal + Skeleton shimmer) | ✅ Done | `Reveal.tsx`, `Skeleton.tsx`; Overview + Login + Layout global search |
| OTP passwordless sign-in (driver flow) | ✅ Done (dev delivery) | SMS provider is a documented stub; `dev_otp` returned only outside production |
| Free APIs: Open-Meteo live weather, OSM tiles, OSRM public routing, Groq/Gemini optional LLM shift brief | ✅ Done | All keyless or free-tier; weather + brief render on Overview; offline/keyless fallbacks explicit and labelled |

## Hardening pass — 2026-12-18 (verified in sandbox)
| Change | Evidence |
|---|---|
| `/emergency/assign` now refuses non-VERIFIED incidents (previously only `/recommend` did) | `test_assign_requires_verified_incident` |
| `PATCH /incidents/{id}/status` can no longer set VERIFIED / FALSE_ALARM directly — only `/verify` and `/reject`, so the human decision is always recorded | `test_status_patch_cannot_bypass_verification` |
| `/ws/monitoring` withholds incident coordinates from roles without `incidents:read` (e.g. DRIVER) | `test_ws_hides_incidents_from_driver` |
| Backend: 50/50 pytest pass · Frontend: 13/13 vitest pass · `tsc -b && vite build` succeeds · `/api/docs` returns 200 | run locally this date |
| Crash / emergency-routing scenarios executed through the Vite proxy against the live API; incidents reached DISPATCH_PENDING only after dual-signal verification | manual run |

## Not done / known gaps (honest list)
| Gap | Severity | Next step |
|---|---|---|
| No TLS / CSP / HSTS; no rate limiting; bearer JWT in localStorage | 🔴 blocking public deploy | Ingress TLS + security headers; slowapi; httpOnly cookie refresh |
| SQLite dev default; PostgreSQL path written but never run | 🟠 | `docker compose up` in CI with Postgres; run Alembic upgrade |
| Analytics window filtering in Python | 🟡 scale-limited | SQL windowing or TimescaleDB; add EXPLAIN review |
| Frontend bundle ~855 kB; no code-splitting | 🟡 perf | Route-level React.lazy; target <300 kB initial |
| Cassandra/Neo4j/Elasticsearch never run against real servers | 🟠 | Boot compose stack in CI; integration tests gated on env vars land with it |
| OTP SMS provider is a stub (dev delivery only) | 🟠 | Integrate MSG91/Twilio-class gateway behind `otp_provider` setting |
| Leaflet tiles need internet; degrade gracefully iframe | 🟡 | Fine on real networks; self-host tiles for air-gapped sites |
| Duplicate LifeBridge assignment rows can appear in tracking | 🟡 cosmetic | Idempotency key on recommend/assign |
| Driver SOS path built but never clicked end-to-end with backend | 🟠 | E2E (Playwright) for driver + dispatcher journeys |
| Hardware never powered on; prices indicative only | 🟠 | Bench pilot: one ESP32 + DHT22 + radar; verify payload contract |
| Metrics are synthetic-labelled; zero field validation | 🔴 cannot claim safety impact | Pilot proposal + ethics/IRB review; MoRTH/NHAI liaison |
| Camera CCTV integration unproven | 🟡 | Fixed-camera trial after homography calibration tooling |
| No i18n wiring despite profile languages | 🟡 | react-intl or similar; bn/hi first |
| Audit export not tested under adversarial input | 🟡 | Add fuzz test; export CSV/PDF story |
| OSRM public demo server dependency if OSRM_URL set | 🟡 | Self-host OSRM for stability |

## Demo accounts (simulation)
`authority@raksha-net.demo / Authority@Raksha123` · `dispatcher@raksha-net.demo / Dispatcher@Raksha123` · `driver@raksha-net.demo / Driver@Raksha123`

## Release checklist before any pilot
- [ ] Legal review (DPDP Act, highway authority permission, signage approvals)
- [ ] DPIA + consent flows validated with real drivers
- [ ] Calibrated speed measurement at ≥1 site with documented method
- [ ] Incident-response drill with dispatch partners
- [ ] Load test (k6) p95 < 300 ms at expected concurrency
- [ ] Dependency audits clean (`pip audit`, `npm audit`)
