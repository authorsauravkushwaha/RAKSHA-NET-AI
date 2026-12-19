# Development Status — RAKSHA-NET AI · 2026-12-19
**Branch:** `arena/9e7cd2cb-raksha-net-ai` (from `0f80ec6` on `main`)
**Overall:** Working v1.0.0 demo. Backend **123** / frontend **17** tests green; CI fixed.
Not production-hardened and **no field evidence** (see gaps and `docs/audit-remediation.md`).

## Audit-remediation pass — 2026-12-19 (100 findings)

The full 100-item audit is answered item-by-item in **`docs/audit-remediation.md`**
(status, file, test). Headline changes in this pass:

| Area | What changed |
|---|---|
| Risk engine v2 | Non-saturating raw index + continuous intensity; physics-based advisory speed (curve/stopping distance); stopping-distance obstacle rule; vehicle-class profiles; configurable env breakpoints; derived confidence; opt-in calibrated probability |
| Near-Miss v2 | PET from observed passage timestamps only; acceleration-aware TTC; separate TTC/PET severity scales; uncertainty-propagated confidence; geometry-based overtake classification; dedup fingerprints; verified-only, 250 m-cell, 30-day-decayed, exposure-normalised hotspots |
| ImpactGuard v2 | Independence per physical device; HMAC-signed evidence; freshness window; noisy-OR fusion; terminal states; dispatch lifecycle preserved; secondary-hazard active-state guard; Idempotency-Key; evidence-derived severity/casualty floor |
| LifeBridge v2 | Stable absolute ETA scoring; configurable/versioned weights; bed-level capacity + diversion; capability freshness; country trauma mapping; capability-first ambulance matching; multi-incident allocation endpoint |
| Security | Hash-chained audit log + `/audit/verify`; consent ledger; access token in memory + httpOnly refresh cookie; per-device telemetry secret (`X-Device-Secret`); ESLint gate; pip-audit/npm-audit gates |
| Scale/ops | Composite query indexes; greatest-n-per-group analytics; PostGIS upgrade script; telemetry benchmark script; DR restore-drill script |
| Research | Training pipeline de-circularised (separate synthetic DGP), region-held-out validation, isotonic calibration, Brier/ECE, honest model card (`validated_on_real_data: false`) |
| CI (#100) | Hardcoded repo path removed; TypeScript lockfile committed; build-before-emit fixed; edge ports parametric (8080/8443) so host 443 no longer conflicts |

**This session — the pivot to "fully software / into the cars":** the project no longer
ships firmware, hardware, flashing, wiring, or a BOM. `hardware/` was repurposed into
`vehicle/` — an **in-vehicle software SDK** that an OEM installs on a car's existing
onboard compute. The car becomes an edge node that runs the agent and streams telemetry
to the existing backend; the privacy / honesty / provenance design is preserved. The
contract is language-agnostic (JSON-Schema) with Python, C/C++ (header-only), and
TypeScript reference SDKs plus a stdlib-only conformance checker that proves the three
agree. See `vehicle/spec.md`, `vehicle/spec/vehicle-telemetry.schema.json`,
`vehicle/conformance/check.py`, and `scripts/vehicle/provision_vehicle.sh`. The field
pilot procedure (`docs/pilot-protocol.md` §2b) now lists the in-vehicle agent as a
valid measurement source **when its signal path is calibrated and signed off**.

## Completed & verified
| Area | Status | Evidence |
|---|---|---|
| Backend API (FastAPI, auth, RBAC, telemetry, risk, near-miss, incidents, emergency, analytics, WS, simulation, admin) | ✅ Done | 123/123 pytest; Alembic head `c1a2b3d4e5f6` |
| Deterministic RiskCast baseline (factor-labelled RF-like scoring) | ✅ Done | `backend/app/services/risk_engine.py`; `/risk/evaluate` unit-tested |
| Crash state machine (dual-signal verify, false-alarm audit) | ✅ Done | `crash_detection.py` + tests; API verify/reject exercised |
| LifeBridge suitability + ETA (OSRM live or labelled fallback-haversine) | ✅ Done | `/emergency/recommend`, `/tracking` tested live — ETA 1.42 min / 3.0 km fallback route |
| Simulation engine (8 scenarios, reset safe) | ✅ Done | Reset fixed (FK-safe delete order); scenarios re-run clean |
| Frontend (React+Vite+TS): 18 pages incl. Emergency Console + Driver PWA | ✅ Done | `npm run build` OK; 13/13 vitest |
| In-vehicle software SDK (`vehicle/`: language-agnostic JSON-Schema contract, Python/C/TS references, conformance checker, OEM porting guide) | ✅ Done — replacement for the removed hardware package | Conformance: Python 9/9 pytest, C ASan/UBSan clean, TS typecheck clean; 8/8 cross-language payloads validated by `vehicle/conformance/check.py`; backend `tests/test_vehicle.py` 3/3 |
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

## Deployment hardening pass — 2026-12-18 (all verified by running, not by reading)
| Gap previously listed | What was done | Evidence |
|---|---|---|
| Postgres path never run | Ran PostgreSQL 16.2 in the sandbox; `alembic upgrade head` on empty DB, `alembic check` (no drift), `downgrade base → upgrade head` round-trip; full suite 69/69 on Postgres + real Redis 6; CI job `backend-postgres` repeats all of it with PostGIS 16 + Redis 7 services | `.github/workflows/ci.yml`, this session |
| Backend Docker image had no Postgres driver (compose pointed at `postgresql+psycopg://`) | Dockerfile now installs `requirements-prod.txt` | `backend/Dockerfile` |
| No TLS / CSP / HSTS / rate limiting | `SecurityHeadersMiddleware` (CSP, XFO, nosniff, COOP, HSTS opt-in), `GlobalRateLimitMiddleware` (Redis fixed-window, separate auth/telemetry budgets, CIDR trusted proxies, RateLimit-* headers), request-ID correlation, tightened CORS methods/headers; nginx edge with TLS 1.2/1.3 + HSTS preload + CSP + limit_req | `backend/app/middleware/`, `deploy/nginx/`, `test_hardening.py` |
| Production could boot with dev defaults | `production_problems()` refuses: dev SECRET_KEY, SQLite, missing Redis, http:// origins, OTP=log, disabled rate limit, implicit demo seed, no bootstrap admin; `create_all` skipped in production | `test_production_gate_*`, CI "Production boot gate" |
| **Demo accounts with public passwords were seeded in production** (found during this pass) | `SEED_DEMO_DATA` gate (forced explicit in prod), `BOOTSTRAP_ADMIN_*` for first admin, demo *Reset* returns 403 when demo data is off (it wipes incident tables) | booted prod mode on Postgres: demo login 401, bootstrap login 200, reset 403, `roads=[]` |
| OTP SMS stub | Real adapters: `webhook`, `msg91`, `twilio` over httpx; delivery failure → 502 and code discarded | `test_hardening.py` (mocked transports) |
| OSRM public server dependency | `osrm` compose service (profile `routing`) + `deploy/osrm/prepare.sh` | `deploy/` |
| Compose required Cassandra/ES/Neo4j/Mongo healthy to boot | moved behind `--profile extended`; lean prod compose added | `docker-compose.yml`, `deploy/docker-compose.prod.yml` |
| Hardware removed (firmware/flashing/wiring/BOM) — replaced by in-vehicle software | `hardware/` repurposed to `vehicle/`; ESP32 `.ino`, Pi gateway, BOM, wiring deleted. Car's onboard compute runs `VehicleAgent` (reads GPS/IMU + OBD-II/CAN, builds events via the shared contract, ships over HTTPS or MQTT through an `OfflineQueue` with exponential back-off). Enrollment is software-only via `scripts/vehicle/provision_vehicle.sh`. No flashing step exists anywhere in the repo. | `vehicle/conformance/check.py` (8/8 cross-language payloads), backend `tests/test_vehicle.py`, CI jobs `vehicle-sdk` + `vehicle-schema` |
| No field data | Provenance contract at the API: `raw_source=real` requires non-simulated sensor + `observed_at` + method/calibration ref, audited to the attesting user; `GET /analytics/provenance` ledger (measured vs simulated, never merged); `scripts/pilot/ingest_field_csv.py` (refuses plate-like ids); `docs/pilot-protocol.md`. **Zero field rows exist — by design until a pilot runs** | `test_real_telemetry_requires_provenance`, migration `b7c1d2e3f4a5` |
| Session refresh bug (found via server log) | client discarded the rotated refresh token and raced parallel refreshes → forced logouts; fixed with single in-flight refresh storing both tokens | `frontend/src/test/api-refresh.test.ts` |

Totals on 2026-12-18: backend **78/78** (SQLite and Postgres+Redis), frontend **16/16**, `tsc -b && vite build` clean, vehicle SDK conformance **8/8** across Python/C/TypeScript via `vehicle/conformance/check.py`, production-mode boot verified.

### This session's "fix it" — the car now actually streams (not just description)
The in-vehicle SDK was wired end-to-end and proven to deliver telemetry into the backend:
- `backend/tests/test_vehicle_agent_e2e.py` — `VehicleAgent` (SimulatedSource + transport) streams events to `POST /api/v1/telemetry`; rows land and are queryable; heartbeat hits `POST /api/v1/sensors/heartbeat`; agent self-polices `raw_source` to non-`real`.
- Demo fleet streams: `seed_vehicle_telemetry` seeds recent `estimated` telemetry for the `vehicle` sensors; `simulation.py` `vehicle_convoy` scenario streams live `estimated` rows (`meta.source="in-vehicle-sdk"`). Both are clearly demo data — `field_data_present` stays `false`.
- `vehicle/sdk/python/run_agent.py` — runnable agent for a real car's compute (env-configured). CI `vehicle-sdk` builds all three languages; `vehicle-conformance` gates payloads.

## GitHub Actions verification — 2026-12-18 run (later regressed; see audit item 100)

> **Correction (2026-12-19):** a later `main` run failed — `ModuleNotFoundError: vehicle_sdk`
> (hardcoded test path), the vehicle-SDK Node setup (missing lockfile) and a host 443 port
> conflict in `stack-smoke`. All three root causes are fixed in this branch; see
> `docs/audit-remediation.md` item 100. The table below describes the earlier green run.

| Previously "never built/run here" | Now proven on a runner |
|---|---|
| Docker images / compose stack | `stack-smoke`: builds backend + TLS edge images, boots Postgres 16 + Redis 7 + backend + nginx with a self-signed cert, `--wait` healthy; probes through HTTPS: health, HSTS/CSP/XFO, HTTP→HTTPS 301, dashboard HTML, demo login 401, bootstrap admin 200, Alembic-owned schema, demo reset 403, WebSocket 101 via nginx, edge rate limit 503s, `/api/docs` 200 |
| In-vehicle SDK across 3 languages | `vehicle-sdk`: builds Python (pytest), C/C++ header-only (g++ ASan/UBSan), TypeScript (tsc) references; emits payloads from each and runs `vehicle/conformance/check.py` — all cross-language payloads validate |
| Vehicle telemetry schema | `vehicle-schema`: JSON-Schema is well-formed and declares the contract; `jsonschema`-validated example when the lib is present |
| Conformance gate | `vehicle-conformance`: checker accepts valid SDK payloads and rejects invalid ones (plate-like id, missing provenance, bad enum) |
| Postgres + Redis path | `backend-postgres`: upgrade/check/round-trip + 69 tests + production-mode boot probe on PostGIS 16 image (drift check now ignores extension-owned tables) |

Things the runner found that the sandbox could not: PostGIS `spatial_ref_sys` drift false-positive; nothing else — the stack booted first time.

## Not done / known gaps (honest list)
| Gap | Severity | Next step |
|---|---|---|
| Bearer JWT in localStorage (XSS-exposed) | 🟠 | httpOnly cookie refresh token; CSP now limits blast radius |
| Analytics window filtering in Python | 🟡 scale-limited | SQL windowing or TimescaleDB; add EXPLAIN review |
| Frontend bundle ~855 kB; no code-splitting | 🟡 perf | Route-level React.lazy; target <300 kB initial |
| Cassandra/Neo4j/Elasticsearch never run against real servers | 🟠 | Boot compose stack in CI; integration tests gated on env vars land with it |
| OTP adapters tested only against mocked HTTP; no live gateway account | 🟡 | Smoke test with a real MSG91/Twilio sandbox before go-live |
| Leaflet tiles need internet; degrade gracefully iframe | 🟡 | Fine on real networks; self-host tiles for air-gapped sites |
| Duplicate LifeBridge assignment rows can appear in tracking | 🟡 cosmetic | Idempotency key on recommend/assign |
| Driver SOS path built but never clicked end-to-end with backend | 🟠 | E2E (Playwright) for driver + dispatcher journeys |
| In-vehicle SDK streams in-simulation (e2e test + `vehicle_convoy` scenario + seeded fleet prove the agent→backend path), but no port has been deployed on a real car's compute, and no field pilot has produced `raw_source=real` rows | 🟠 | Enroll a demo unit with `scripts/vehicle/provision_vehicle.sh`; run a gated `scripts/pilot/run_pilot.py` at one site after ethics review + authority permission (keeps `field_data_present=false` until then) |
| Zero field data — all metrics describe the simulation | 🔴 cannot claim safety impact | Run `scripts/pilot/run_pilot.py` (gated; `--ack-no-safety-claim` required, `--assert-safety-claim` refused) at one site after ethics review + authority permission |
| Camera CCTV integration unproven | 🟡 | Fixed-camera trial after homography calibration tooling |
| No i18n wiring despite profile languages | 🟡 | react-intl or similar; bn/hi first |
| Audit export not tested under adversarial input | 🟡 | Add fuzz test; export CSV/PDF story |
| OSRM service defined but not booted in CI (needs an OSM extract) | 🟡 | run `deploy/osrm/prepare.sh` with a small Geofabrik extract in a nightly job |


## Demo accounts (simulation)
`authority@raksha-net.demo / Authority@Raksha123` · `dispatcher@raksha-net.demo / Dispatch@Raksha123` · `driver@raksha-net.demo / Driver@Raksha123`

## Release checklist before any pilot
- [ ] Legal review (DPDP Act, highway authority permission, signage approvals)
- [ ] DPIA + consent flows validated with real drivers
- [ ] Calibrated speed measurement at ≥1 site with documented method
- [ ] Incident-response drill with dispatch partners
- [ ] Load test (k6) p95 < 300 ms at expected concurrency
- [ ] Dependency audits clean (`pip audit`, `npm audit`)
- [x] `pytest` green on PostgreSQL (sandbox 2026-12-18; CI job added)
- [x] Production boot gate refuses unsafe config
