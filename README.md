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
Use Python 3.11+ and Node.js 24 LTS.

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

## Automaker bench evaluation

The authority demo account opens **Vehicle Pilot**. Check the real local API/database probe, review simulated and non-simulated vehicle registrations separately, and run `./scripts/vehicle/bench-check.sh` for an offline SDK payload smoke test. Follow the [OEM bench evaluation guide](docs/oem-bench-evaluation.md) for evidence to collect before a controlled vehicle pilot. Passing the bench check does not authorize deployment.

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
- Run it: `python3 vehicle/sdk/python/run_agent.py` launches the reference agent.
  Use an enrolled per-vehicle secret and supply a reviewed OEM adapter for real hardware.
  See the [Linux release template and remaining approval gates](deploy/vehicle/README.md).

## With Docker
```bash
SECRET_KEY=$(openssl rand -hex 32) docker compose up --build
# frontend → http://localhost:8080   backend → http://localhost:8000
```

## Repository layout
```
backend/        FastAPI + SQLAlchemy (SQLite dev / PostgreSQL prod). 123 passing tests.
frontend/       React 18 + Vite + TypeScript + Tailwind + Leaflet + Recharts. 17 passing tests.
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
- RiskCast (operational, `riskcast-baseline-2.0`) is a deterministic, factor-labelled heuristic with
  configurable weights/thresholds and physics-based advisory speeds. It is not a validated crash predictor.
- The research model in `ai-engine/training/` is trained on a **separate synthetic crash-propensity process**
  (no longer on rule-engine labels), is calibrated with isotonic regression, and is evaluated on a held-out
  synthetic region. Model card: `validated_on_real_data: false`. Do not quote its metrics as road performance.
- Calibrated probabilities are opt-in (`RISK_CALIBRATION_PATH`); the API reports whether the curve was fitted
  on real data. **No crash-prediction or mortality-reduction claim is made.**
- Tokens: the access token is kept in memory only; the refresh token lives in an httpOnly `SameSite=Strict` cookie.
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
cd backend && . .venv/bin/activate && python -m pytest -q     # 123 passed
cd frontend && npm ci && npm run lint && npm test              # 17 passed (vitest)
cd frontend && npm run build
python ai-engine/training/train_risk_model.py --smoke --out /tmp/riskcast   # pipeline + artefact contract
```
CI also runs: Alembic migrate + drift check + downgrade/upgrade round-trip on PostgreSQL 16 + Redis,
the production boot gate, the full compose stack behind TLS, cross-language vehicle-SDK conformance,
`pip-audit` / `npm audit` security gates, and the model-artefact honesty contract.

Every finding from the 100-item audit is tracked in **`docs/audit-remediation.md`**
(fixed / improved / documented / open-with-owner).

## Production readiness
See `docs/production-readiness.md`, `backend/security-review.md`, `backend/performance.md`.
The API now ships rate limiting, CSP/HSTS/security headers, a production config gate, hash-chained audit
logs, httpOnly refresh cookies, device credentials and dependency-audit gates. Still outstanding for any
public deployment: secret manager, PostgreSQL HA + PITR drill sign-off, load-test report at target scale,
a third-party penetration test, and the field/partner evidence listed in `docs/audit-remediation.md`. This system is not
certified for medical, enforcement or life-safety actuation.

## Licence & legal
MIT — see [`LICENSE`](LICENSE). The licence text is followed by a safety notice: this software is
decision support, not a validated safety system.
Maps © OpenStreetMap contributors (ODbL). Bundled corridor geography is demonstration data.
This repository implies **no government endorsement** (NHAI/PWD/MoRTH/police) of any kind.

### Odisha safety map and public field reporting

Open `/odisha-safety` to browse the statewide road basemap and report a hazard
or gateway validation observation without signing in. Urgent flags prioritize
review; they do not page emergency services. Authorized road staff use **Field
Report Review** to corroborate and publish short-lived road advisories. Gateway
evidence remains private to authorized reviewers and does not confer release
approval. Do not expose the local demo accounts to public intake.

The map uses OpenStreetMap as geographic context. It does not claim a complete
or live inventory of official black spots. Its links take you to the official
Odisha district/year lookup and national MoRTH portal. A blank map is not a
clearance to travel. Verify current conditions through official sources.
