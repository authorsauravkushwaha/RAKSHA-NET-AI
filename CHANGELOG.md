# Changelog
## [1.2.0] — 2026-12-18
### Added
- **Free API layer** (`docs/free-apis.md`): Open-Meteo live corridor weather card on Overview (no key, explicit offline state), optional Groq/Gemini free-tier keys (browser-local only) powering a one-tap **AI shift brief** with a clearly-labelled on-device template fallback; Settings → Free APIs & AI panel.
### Notes
- No paid service is required anywhere; every external value is source-labelled. Preview tiles re-registered.

## [1.1.0] — 2026-12-18
### Added
- **Redis auth tier** (login-adjacent everything): OTP request/verify (6-digit, hashed, ≤5 min TTL, ≤5 attempts, 60 s resend cooldown, 5 req/h/target) on `/auth/otp/*`; jti-stamped tokens with server-side **refresh rotation**; `logout` denylists the access token (optional `x-refresh-token`); new `logout-all` revokes all refresh sessions; fixed-window HTTP rate limiting (240/min/IP) now Redis-backed; cache-aside for `analytics/overview` (15 s TTL, `cached` flag in response).
- **Typo-tolerant global search** `GET /api/v1/search` — Elasticsearch fuzzy multi-match when `ELASTICSEARCH_URL` set; otherwise a clearly-labelled `local-fuzzy` matcher that returns *related* results plus a did-you-mean suggestion. Never a bare "not found".
- **MongoDB** evidence blob store (additive to Postgres IncidentEvidence) — `/evidence/{incident_id}`, `status/mongo`.
- **Cassandra** append-only telemetry time-series sink (TTL 90 d, hourly buckets) — soft-fail, Postgres stays SoR.
- **Neo4j** derived relationship read model (segment↔sensor↔incident↔ambulance↔hospital) with sync hooks in the dispatch path — soft-fail, rebuildable.
- **Push-reveal loading UX**: `Reveal` (IntersectionObserver staggered transitions, reduced-motion aware) + shimmer `Skeleton` components; Overview uses skeleton grids; global typo-tolerant search bar in the app shell with related-results dropdown.
- **OTP passwordless sign-in** in the login UI (dev delivery via server log / `dev_otp`, production requires SMS gateway).
- Premium **pilot proposal** `proposal/RAKSHA-NET-Proposal.html` (dark navy + emerald): solar node concept, five-layer AI architecture incl. polyglot persistence, rural speed management, pilot phases with gated KPIs labelled as targets, responsible-deployment rules.
- `docs/architecture-data-tiers.md` — placement matrix, degraded modes, verification notes.
- `backend/requirements-test.txt` (fakeredis, mongomock) — CI updated to use it.

### Honesty notes
All new external services are config-gated; without them the demo runs zero-infrastructure (in-memory shim labelled as such; ES/Cassandra/Neo4j return explicit disabled states). SMS delivery is a documented stub.

## [1.0.0] — 2026-12-18
### Added
- FastAPI backend: JWT auth + RBAC (6 roles), telemetry ingest, RoadSense risk engine with factor-labelled advisory speeds, Near-Miss Memory (TTC/PET + hotspot weights), ImpactGuard crash state machine with dual-signal verification, LifeBridge suitability-ranked dispatch (OSRM live or labelled fallback-haversine), analytics endpoints, WebSocket live monitoring, simulation engine (8 scenarios), audit logs.
- React/TypeScript frontend: 16 authority pages, Emergency Console, Driver PWA home. Vitest suite (13 tests).
- Hardware reference: ESP32 firmware, Raspberry Pi gateway (SQLite WAL ring buffer + FIFO replay), MQTT QoS1 protocol doc, BOM (₹9k–15k prototype), wiring diagram, safety notes.
- `ai-engine`: OpenCV MOG2 detector with calibration gate, centroid tracker, TTC/PET, reproducible RiskCast experiment (synthetic-data distillation; metrics labelled).
- Docs: PRD, privacy (DPDP), safety analysis, country profiles (IN/NP/BD/KE/DE/SE/GENERIC), incident response, demo script, OpenAPI reference, data provenance policy.
- Ops: Dockerfile×2, docker-compose (postgres+postgis, redis), scripts/setup.sh, run-demo.sh, health-check.sh, seed.py.

### Fixed
- Simulation reset FK-ordering 500; emergency-routing scenario now matches VERIFIED or DISPATCH_PENDING incidents.
- DRIVER role gained `near_miss:write` to match UI calls.
- Vite preview host allowlist for sandboxed previews.

### Known limitations
Synthetic/simulated data only; no field validation; no rate limiting; no TLS; metrics fit synthetic labels only — no safety-impact claims.
