# Security Policy

## Reporting
Do not open public issues for vulnerabilities. Email the maintainers (contact in `docs/product-requirements.md`)
with: description, reproduction steps, impact, suggested fix. We aim to acknowledge within 72 hours.

## In scope
Backend API, frontend, reference firmware/gateway, auth and RBAC, data-handling flows.

## Out of scope
Denial-of-service without a demonstrated business impact, social engineering, physical attacks on reference hardware.

## Known limitations (see backend/security-review.md)
No rate limiting or brute-force lockout out of the box; demo bearer tokens stored client-side;
no third-party penetration test performed. Demo accounts are public by design.

## Hardening baseline for deployment
1. TLS at ingress; HSTS; CSP tightening
2. `ENVIRONMENT=production` + strong `SECRET_KEY` (≥32 random chars)
3. Rotate demo accounts or delete them
4. Enable audit log export to immutable storage
5. Run `pip audit` / `npm audit` in CI; pin dependencies
6. Enable database encryption at rest (provider-managed) + encrypted backups
