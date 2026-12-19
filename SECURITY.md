# Security Policy

## Reporting
Do not open public issues for vulnerabilities. Email the maintainers (contact in
`docs/product-requirements.md`) with: description, reproduction steps, impact and a
suggested fix. We aim to acknowledge within 72 hours.

## In scope
Backend API, frontend, in-vehicle SDK, auth/RBAC, provenance and audit flows, data handling.

## Out of scope
Denial-of-service without demonstrated business impact, social engineering, physical
attacks on reference hardware.

## Implemented controls (this revision)

| Control | Where |
|---|---|
| Rate limiting (per-IP global, auth, telemetry) | `app/middleware/rate_limit.py` (Redis fixed window) |
| Security headers (CSP, HSTS, X-Frame-Options, nosniff, referrer-policy, permissions-policy) | `app/middleware/security_headers.py` + `deploy/nginx` |
| Production config gate (refuses dev SECRET_KEY, SQLite, missing Redis, http origins, OTP=log, demo seed) | `Settings.production_problems()` |
| RBAC with least privilege, per-endpoint permissions | `app/core/roles.py`, `app/api/deps.py` |
| Access token: memory only (never localStorage); refresh token: httpOnly + SameSite=Strict cookie scoped to `/api/v1/auth`, rotated on use | `app/api/auth.py`, `frontend/src/lib/api.ts` |
| Tamper-evident audit log (SHA-256 hash chain) + `GET /api/v1/admin/audit/verify` | `app/services/audit.py` |
| Per-device credential binding for sensors (`X-Device-Secret`, SHA-256 digest stored) | `app/api/sensors.py` |
| HMAC-SHA256 device signatures for incident evidence (`REQUIRE_SIGNED_EVIDENCE` to enforce) | `app/services/crash_detection.py`, `app/api/incidents.py` |
| Idempotency keys on incident/evidence creation | `app/services/idempotency.py` |
| Consent ledger (append-only, purpose-bound) | `app/models` `ConsentRecord`, `/users/me/consent` |
| Dependency auditing in CI (blocking) | `.github/workflows/ci.yml` → `pip-audit`, `npm audit --omit=dev --audit-level=high` |
| Frontend lint as a blocking gate (no `|| true`) | `frontend/.eslintrc.cjs`, `npm run lint` |

### Known limitations (unchanged from the security self-review)
- No third-party penetration test has been performed (`backend/security-review.md` is an
  engineering self-review, not an audit opinion).
- Optional datastores (MongoDB, Cassandra, Elasticsearch, Neo4j) are exercised against mocks
  or in disabled mode in CI; boot them against real servers before relying on them.
- Audit-chain anchoring to external write-once storage is not implemented. The chain detects
  tampering, but an attacker with database write access can recompute it.
- Demo accounts exist when `SEED_DEMO_DATA=true` (never in production; the config gate
  refuses that combination unless explicitly overridden for a throwaway demo).
- The ML artefact is research-only; it is not loaded by the API.
- Frontend AI keys (optional Groq/Gemini) are user-supplied and stored in `localStorage`.
  They are not RAKSHA-NET credentials and never reach this backend.

## Hardening baseline for deployment
1. TLS at ingress; HSTS; keep CSP locked down (the edge sets it).
2. `ENVIRONMENT=production` + strong `SECRET_KEY` (≥32 random chars) from a secret manager.
3. Disable/rotate demo accounts; bootstrap the first admin explicitly.
4. Export audit logs to write-once storage (bucket with object-lock) and anchor the chain head daily.
5. Keep dependency audits green; pin and review updates.
6. Database encryption at rest + encrypted backups; run `scripts/dr/restore_drill.sh` and sign the record.
7. Provision device credentials for every deployed sensor; rotate on decommission.
