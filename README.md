# RAKSHA-NET AI — Predictive Road Intelligence + Emergency Response

> **Demo software for decision-support research. All data is simulated and labelled as such.**
> RAKSHA-NET helps road authorities, emergency dispatchers and drivers by detecting corridor risk
> *before* crashes, verifying suspected crashes with dual signals, and recommending — never ordering —
> the nearest suitable ambulance and trauma-capable facility.

## What it does
1. **RoadSense** — segment-level corridor risk scoring (deterministic, explainable RiskCast baseline) with factor-labelled advisory speeds.
2. **Near-Miss Memory** — conflict events with Time-to-Collision (TTC) and Post-Encroachment Time (PET); hotspot weights learn from repeat conflicts.
3. **ImpactGuard** — crash state machine `NORMAL → SUSPECTED → CORROBORATING → VERIFIED → DISPATCH_PENDING → ACKNOWLEDGED → RESPONDING → RESOLVED`, with `FALSE_ALARM` terminal and human verification required.
4. **LifeBridge** — ambulance × hospital suitability matching, route ETA (live OSRM or explicitly-labelled `fallback-haversine`), full dispatch lifecycle and closure audit.

## Live proposal site
The static pilot-proposal page is deployed by `.github/workflows/pages.yml` on every push to `main`:

- **https://authorsauravkushwaha.github.io/RAKSHA-NET-AI/** (this repo's Pages site)
- Root-domain **https://authorsauravkushwaha.github.io/** serves a separate user-site repo (`authorsauravkushwaha.github.io`) — create it empty, push the root `index.html` of this repo to it, and the same URL hosts this page.

Pages hosts static files only — the FastAPI backend does not run there (clone-and-run below for the full app).

## Quick start (local, ~10 minutes, zero hardware)
```bash
cp .env.example .env          # dev defaults are safe for local use
./scripts/setup.sh            # venv + Python deps + Node deps + DB (SQLite dev default)
./scripts/run-demo.sh         # backend :8000 + frontend :5173
```
Open http://localhost:5173 and sign in with the **public demo accounts** (simulation only):

| Role | Email | Password |
|---|---|---|
| Traffic authority | `authority@raksha-net.demo` | `Authority@Raksha123` |
| Emergency control | `dispatcher@raksha-net.demo` | `Dispatcher@Raksha123` |
| Driver (opt-in) | `driver@raksha-net.demo` | `Driver@Raksha123` |

Backend API docs: http://localhost:8000/api/docs

**Demo flow in 2 minutes:** Simulation Centre → `crash` → watch the incident move `SUSPECTED → VERIFIED →
DISPATCH_PENDING` → Emergency Response page shows the ambulance/hospital recommendation with ETA + route provider
label → assign → Emergency Console (full-screen dispatcher view) to acknowledge/close → Audit Logs show every action.

## In-vehicle: installing RAKSHA-NET into a car (software only)

RAKSHA-NET is now fully software — "into the upcoming cars" means deploying the
in-vehicle agent on a car's onboard compute (head unit, telematics box, or fleet
gateway) and streaming privacy-safe telemetry to the backend. There is **no firmware
and no flashing step**.

- Contract: `vehicle/spec/vehicle-telemetry.schema.json` (language-agnostic).
- Reference SDKs: Python, C/C++ (header-only), TypeScript — `vehicle/sdk/`.
- Conformance: `vehicle/conformance/check.py` validates payloads from any language.
- Enrollment: `scripts/vehicle/provision_vehicle.sh` registers the car as a
  `sensor_type=vehicle` edge node and runs a local conformance self-check.
- Porting guide: `vehicle/spec.md`. Data-honesty and privacy rails (raw_source=real
  needs provenance; no plate/VIN/face ever leaves the device) are preserved.
- Run it: `python3 vehicle/sdk/python/run_agent.py` launches the agent on a car's
  compute (env-configured backend/token/source). The demo fleet already streams
  `estimated` telemetry (`meta.source="in-vehicle-sdk"`) so the UI shows cars moving.

## With Docker
```bash
SECRET_KEY=$(openssl rand -hex 32) docker compose up --build
# frontend → http://localhost:8080   backend → http://localhost:8000
```

## Repository layout
```
backend/        FastAPI + SQLAlchemy (SQLite dev / PostgreSQL prod). 31 passing tests.
frontend/       React 18 + Vite + TypeScript + Tailwind + Leaflet + Recharts. 13 passing tests.
ai-engine/      CV adapter (OpenCV), trajectory TTC/PET, reproducible RiskCast experiment pipeline.
vehicle/        In-vehicle software SDK (the car runs RAKSHA-NET): language-agnostic JSON-Schema contract, Python/C/TypeScript reference SDKs, conformance checker, and the OEM porting guide. Fully software — no firmware, no flashing.
iot/            Pointers into vehicle/ (MQTT + payload contract, in-vehicle gateway, SDK) — keeps repo layout predictable.
simulation/     Scenario catalogue, JSONL fuzzer, fixtures. All synthetic.
scripts/        setup.sh · run-demo.sh · health-check.sh · seed.py
docs/           Product requirements, demo script, privacy, safety analysis, country profiles, incident response.
data/           Schemas, provenance policy, synthetic fixtures.
```

## Provenance & honesty rails (read before judging)
- Every row/metric carries `raw_source ∈ {real, simulated, uploaded, estimated}` and analytics carry `measurement_note` — **synthetic data cannot masquerade as field measurement**.
- Radar/CV speeds from the reference hardware are **uncalibrated** ⇒ labelled `estimated`.
- RiskCast v1 is a deterministic, factor-labelled heuristic. The RandomForest artifact in
  `ai-engine/training/artifacts/` distils that heuristic on synthetic data (F1 0.88 on held-out synthetic
  samples — i.e. it fits the rules, not the road). **No crash-prediction or mortality-reduction claim is made.**
- No automatic emergency dialing, no enforcement, no fines — ever. Humans dispatch.

## Free APIs wired in
Open-Meteo (live corridor weather, no key) · OpenStreetMap tiles · OSRM public routing (optional live routes) · optional Groq/Gemini **free-tier** LLM keys (browser-local storage) powering the one-tap AI shift brief — with a clearly-labelled on-device template fallback. No paid service is required anywhere. See `docs/free-apis.md`.

## In-vehicle software: installing RAKSHA-NET into cars (no firmware)
RAKSHA-NET is fully software. The car's onboard compute runs the in-vehicle agent
(`vehicle/sdk/`) and streams privacy-safe telemetry to the backend. There is no flashing
step. The field pilot still needs a human at a site, but the gated tooling lives in-repo:

- `scripts/vehicle/provision_vehicle.sh` enrolls a car as a `sensor_type=vehicle` edge node
  (software identity + config + local conformance self-check).
- `vehicle/conformance/check.py` validates every emitted payload against the language-agnostic
  contract (`vehicle/spec/vehicle-telemetry.schema.json`); CI runs it across Python/C/TypeScript.
- `scripts/pilot/run_pilot.py` runs `docs/pilot-protocol.md` end-to-end and **refuses any safety
  claim** (`--ack-no-safety-claim` required, `--assert-safety-claim` rejected). It is the only path
  that flips `GET /api/v1/analytics/provenance → field_data_present` to `true`.

See `DEVELOPMENT_STATUS.md` for exactly what is proven vs. still pending a real site pilot.

## Data tier (polyglot persistence)
PostgreSQL is the system of record. **Redis** powers login-adjacent state — OTPs (hashed, ≤5 min TTL), refresh-session rotation/denylist, HTTP rate limiting and the analytics cache-aside. **MongoDB** stores flexible evidence blobs (additive). **Cassandra** is the append-only telemetry sink (TTL 90 d). **Elasticsearch** drives typo-tolerant global search ("Kharagpoor" → Kharagpur); without ES the API serves a clearly-labelled local fuzzy matcher — never a bare "not found". **Neo4j** holds the derived segment↔incident↔asset relationship graph. Full placement matrix + degraded modes: `docs/architecture-data-tiers.md`. Dev boots with an in-memory Redis shim and all other stores disabled — demo works zero-infrastructure; compose provisions everything (`docker compose up`).

## Country deployment
Runtime-selectable profiles (`COUNTRY_PROFILE=IN|NP|BD|KE|DE|SE|GENERIC`) or JSON overrides
(`COUNTRY_CONFIG_PATH`). See `docs/country-profile.md`. Bundled profiles are planning defaults —
local law always wins.

## Testing
```bash
cd backend && . .venv/bin/activate && python -m pytest -q     # 31 passed
cd frontend && npm test                                        # 13 passed (vitest)
```

## Production readiness
See `docs/production-readiness.md`, `backend/security-review.md`, `backend/performance.md`.
Demo is **not** hardened: add TLS, rate limiting, CSP/HSTS, secret rotation, PostgreSQL HA,
dependency audits and a load test before any public deployment. This system is not
certified for medical, enforcement or life-safety actuation.

## Licence & legal
Demo/research code. Maps © OpenStreetMap contributors (ODbL). Bundled corridor geography is demonstration data.
This repository implies **no government endorsement** (NHAI/PWD/MoRTH/police) of any kind.
