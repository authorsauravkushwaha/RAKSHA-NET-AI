# Privacy & Data Governance — RAKSHA-NET AI
**Date** 2026-12-18 · Not legal advice. Consult counsel for your jurisdiction (India: DPDP Act 2023 + SPDI Rules).

## Data we process
| Data | Classification | Retention | Notes |
|---|---|---|---|
| Roadside sensor aggregates (counts, speeds, weather) | Non-personal by design | 90 days raw, aggregates thereafter | No images stored |
| Driver telemetry (opt-in) | Pseudonymous personal data | Raw 72 h, derived features 30 days | Anonymous mode: no account link |
| Crash incidents | Operational, may include injuries | 7 years (recommended; set by deployer) | Access-restricted, audit-logged |
| Audit logs | Operational | 2 years | Required for accountability |

## Principles implemented in code
- **Consent-first:** driver UI shows explicit toggles; anonymous mode never writes to user tables (demo implements consent UI; real enforcement needs backend consent ledger).
- **Purpose limitation:** telemetry used only for risk/hazard scoring and response recommendation; never for enforcement.
- **Data minimisation:** camera path derives metadata (centroid/box) — no frames persisted.
- **Erasure:** `DELETE /api/v1/driver/me` (or admin erasure endpoint) provides account+telemetry deletion.
- **Portability:** `GET /api/v1/driver/me/export` returns everything we hold.

## Driver rights (DPDP-aligned)
Access · correction · erasure · withdrawal of consent · nomination (India: via grievance officer contact you configure).

## Deployer obligations
- Publish a privacy notice naming purpose, retention, contact.
- Signage near roadside units (see hardware/safety-notes.md) describing monitoring (NOT impersonating official signage).
- Breach notification procedure per jurisdiction (India: Data Protection Board rules as notified).
- DPIA before pilot; independent ethics review for crash-adjacent research use.

## What we explicitly do not do
- No face recognition, no plate capture, no tracking across sites, no sale of data, no advertising IDs.
- No automated emergency dialing; human dispatch only.
