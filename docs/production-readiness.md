# Production Readiness — RAKSHA-NET AI
**Verdict: NOT READY.** A credible demo exists; a safety-adjacent field system it is not.
Use this as the gate list before any pilot or public deployment.

## Deployment checklist
### Infrastructure
- [ ] PostgreSQL 16 + PostGIS (compose included; GeoPandas not required by current schema)
- [ ] Redis for cache/rate limiting (client wired in compose; app uses it when configured)
- [ ] Reverse proxy with TLS 1.3 (Caddy/nginx/ALB) + HSTS + CSP + X-Frame-Options
- [ ] Secrets via vault/SSM — never `.env` on disk in production
- [ ] Object storage (S3-compatible) for future evidence assets (none in v1)
- [ ] Backups: PITR for Postgres; restore drill documented
### Application
- [ ] `ENVIRONMENT=production` (refuses dev SECRET_KEY)
- [ ] Alembic migrations as sole schema authority (`alembic upgrade head` on boot)
- [ ] Rate limiting on `/auth/*` and telemetry ingest
- [ ] Structured JSON logs → SIEM; correlation IDs
- [ ] Health checks wired to orchestrator liveness/readiness
### Safety & governance
- [ ] Human-in-the-loop verified in UAT by dispatch partners
- [ ] Audit log retention + tamper-evidence (hash chain or WORM sink)
- [ ] DPIA signed; consent ledger tested; erasure drill executed
- [ ] False-positive/negative rates measured on instrumented site before public claims
### Verification
- [ ] `pytest` green in CI on PostgreSQL (not just SQLite)
- [ ] Frontend build warns clean; bundle < 400 kB initial
- [ ] Playwright E2E: login → simulate crash → verify → assign → close
- [ ] Load test report committed to `docs/`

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
