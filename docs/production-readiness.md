# Production Readiness — RAKSHA-NET AI
**Verdict: deployable as a decision-support pilot behind the hardened stack; NOT validated as a safety system.** Infrastructure/application gates below are met and enforced at boot; the safety & governance items require a field pilot (see `docs/pilot-protocol.md`).
Use this as the gate list before any pilot or public deployment.

## Deployment checklist
### Infrastructure
- [ ] PostgreSQL 16 + PostGIS (compose included). Portable schema keeps lat/lng; `deploy/postgis/spatial.sql` adds geometry + GiST indexes for spatial queries at scale
- [x] Redis for sessions/OTP/rate limiting — mandatory in production (gate refuses without it)
- [x] Reverse proxy with TLS 1.3 + HSTS + CSP + X-Frame-Options (`deploy/nginx`, headers also set by the API)
- [ ] Secrets via vault/SSM — never `.env` on disk in production
- [ ] Object storage (S3-compatible) for future evidence assets (none in v1)
- [ ] Backups: PITR for Postgres. Restore drill is scripted (`scripts/dr/restore_drill.sh`) but no signed drill record exists yet
### Application
- [x] `ENVIRONMENT=production` gate (refuses dev SECRET_KEY, SQLite, no Redis, http origins, OTP=log, demo seed)
- [x] Alembic migrations as sole schema authority (`create_all` skipped in production)
- [x] Rate limiting on `/auth/*`, telemetry ingest and all routes (Redis fixed window)
- [ ] Structured JSON logs → SIEM; correlation IDs
- [ ] Health checks wired to orchestrator liveness/readiness (`/api/v1/health` exists; probes not yet configured in a real orchestrator)
### Safety & governance
- [ ] Human-in-the-loop verified in UAT by dispatch partners
- [x] Audit log hash chain + `GET /api/v1/admin/audit/verify` (tamper-evident)
- [ ] Audit export to WORM/object-lock storage + daily chain-head anchoring
- [x] Consent ledger implemented and tested (`/users/me/consent`)
- [ ] DPIA signed; erasure drill executed
- [ ] False-positive/negative rates measured on instrumented site before public claims (only process indicators exist: `/analytics/detection-quality`)
### Verification
- [x] `pytest` green on PostgreSQL 16 + Redis (sandbox run + CI job `backend-postgres`)
- [ ] Frontend build warns clean; bundle < 400 kB initial
- [ ] Playwright E2E: login → simulate crash → verify → assign → close (API-level workflow is covered by pytest)
- [ ] Load test report committed to `docs/` — benchmark harness exists (`scripts/bench/telemetry_scale.py`), no committed 1M-row run yet

## Environment variables
See `.env.example` — every variable documented. App fails fast on missing SECRET_KEY in production.

## Cost envelope (rough, India 2026, single corridor pilot)
- Cloud: ~₹8–20k/month (VM + managed Postgres + LB). Edge hardware: ₹10–15k per site one-time.
- Human ops dominate: 0.2–0.5 FTE dispatcher liaison + monthly audits.

## Cutover order
1. Stand up parallel staging → run demo scenarios → sign-off.
2. Dark-launch (ingest only, no operator UI) for 2–4 weeks; compare with known incident reports.
3. Shadow mode (recommendations shown, not acted on) — measure agreement.
4. Assisted dispatch with explicit operator acceptance; measure override rate.
5. Only then consider any automated actuation — and only after independent safety case.
