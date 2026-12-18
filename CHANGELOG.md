# Changelog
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
