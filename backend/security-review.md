# Security Review — RAKSHA-NET AI v1.0.0
**Date:** 2026-12-18 · **Scope:** backend API + demo stack · **Reviewer:** engineering self-review (not a third-party pentest)

## Summary
| Domain | Status |
|---|---|
| Authentication | ✅ JWT (HS256), short-lived access tokens + refresh; bcrypt via passlib-style hashing (pbkdf2 fallback verified by tests) |
| Authorization (RBAC) | ✅ Role permission matrix (`app/core/roles.py`); DRIVER cannot verify incidents or dispatch |
| Demo credentials | ⚠️ Seeded demo accounts are intentionally public in README; banner + logs warn. `ENVIRONMENT=production` refuses default SECRET_KEY |
| SQL injection | ✅ SQLAlchemy parametrised queries throughout; no raw SQL string interpolation (verified by grep audit) |
| XSS | ✅ React escapes by default; no `dangerouslySetInnerHTML` anywhere in frontend (grep-verified) |
| CSRF | ✅ Bearer-token API (not cookie auth) ⇒ CSRF not applicable; CORS allowlist configurable via `CORS_ORIGINS` |
| Rate limiting | ⚠️ **Not implemented.** Mitigation for demo: none exposed publicly. **Production must add** (e.g. `slowapi`, or gateway-level) — see docs/production-readiness.md |
| Secrets management | ✅ `.env` gitignored; `.env.example` contains placeholders only; SECRET_KEY strength validated |
| Input validation | ✅ Pydantic v2 schemas on every mutating endpoint; enums/ranges enforced; radius/days bounded |
| Error leakage | ✅ Handlers return generic 500 bodies; stack traces logged server-side only |
| Dependency vulnerabilities | ⚠️ Run `npm audit` / `pip audit` before any public release (recorded as residual risk) |
| TLS | ⚠️ Dev HTTP only; production must terminate TLS at reverse proxy (nginx sample included in frontend/nginx.conf serves HTTP; put behind LB/ingress with certs) |
| File upload | n/a (no uploads in v1) |
| Privacy / consent | ⚠️ Driver location + CCTV-adjacent data: consent model documented in docs/privacy.md; camera CV runs locally, no frames leave edge |
| Audit logging | ✅ AuditLog table records privileged actions (verify/assign/settings/export) with actor, target, outcome |
| Security headers | ⚠️ nginx.conf lacks HSTS/CSP — add at TLS termination layer |

## Confirmed fixes during this engagement
- RBAC gap: DRIVER previously lacked `near_miss:write`, blocking legitimate hazard reports (fixed; matrix re-audited against frontend call sites).
- Simulation reset FK-ordering bug that produced a 500 and could leave partial deletes (fixed, FK-safe order).

## Top residual risks (production blockers)
1. No transport security / HSTS / CSP headers (add at ingress).
2. No rate limiting or brute-force lockout on `/auth/login` (add `slowapi` or API-gateway throttling; add account lockout policy).
3. Demo auth is bearer-JWT in localStorage on the frontend (acceptable for demo; production consider httpOnly cookies + refresh rotation).
4. Dependency CVEs unverified for this snapshot — run audits in CI.
5. Single-node SQLite default; no replication/backups strategy (PostgreSQL + WAL/archive needed).

## Not claimed
No penetration test has been performed. This document is an engineering checklist, not an assurance certificate.
