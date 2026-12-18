# Demo Flow — State Machine Cheat Sheet
## Crash lifecycle
NORMAL → SUSPECTED (1st signal) → CORROBORATING (pending 2nd) → VERIFIED (2 signals or operator)
→ DISPATCH_PENDING (LifeBridge recommendation) → ACKNOWLEDGED (dispatcher) → RESPONDING (ambulance en route) → RESOLVED (closed)
Branch: SUSPECTED → FALSE_ALARM (operator reject, audit-logged) — terminal.
## APIs
- POST /api/v1/simulation/start {"scenario":"crash","speed":1}
- POST /api/v1/incidents/{id}/verify | /reject
- GET  /api/v1/emergency/{id}/tracking
- POST /api/v1/emergency/{id}/assign · /close
See docs/openapi-reference.md for full schema dump.
