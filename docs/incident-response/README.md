# Incident response (operational playbook for the platform itself)

## Severity matrix
| Sev | Definition | Response target | Example |
|---|---|---|---|
| SEV-1 | Data exposure / auth bypass / false crash page causing uncontrolled dispatch | Immediate kill-switch (`DISABLE_DISPATCH=true` roadmap) + notify authorities | JWT forgery |
| SEV-2 | Wrong critical decision support (bad assignment shown as confirmed) | < 1 h fix + manual compensation | Routing fallback shown as live without label |
| SEV-3 | Degraded demo/monitoring | < 24 h | WS disconnect, dashboard blank |
| SEV-4 | Cosmetic | next release | mislabelled tooltip |

## Runbook (SEV-2 example)
1. Confirm blast radius (which dispatches were influenced? `audit_logs` table).
2. Freeze: set all active recommendations to advisory-only banner (config toggle roadmap).
3. Notify: authority supervisor + affected ambulance bases; document in incident log.
4. Fix forward: patch → regression test → replay scenario 5/6 → sign-off.
5. Postmortem within 72 h: blameless, written, committed to this folder as `YYYY-MM-DD-*.md`.

## Data breach
1. Rotate `SECRET_KEY` (invalidates tokens) — expect re-login.
2. Invalidate refresh tokens (DB sweep or table truncate of tokens if adopted).
3. Assess exfil via audit logs; notify affected drivers per consent policy.
4. Regulator: India DPDP Act 2023 obligations (see docs/privacy.md) — consult counsel; this is not legal advice.
