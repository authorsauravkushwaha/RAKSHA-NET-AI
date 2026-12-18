# Product Requirements — RAKSHA-NET AI
**Version** 1.0.0 · **Date** 2026-12-18 · **Owner** RAKSHA-NET project

## 1. Problem
India (and peer countries) lose ~170,000+ lives to road traffic annually (MoRTH). Hotspots are known late,
interventions are reactive, and post-crash response is coordinated by phone trees. RAKSHA-NET targets the full loop.

## 2. Users & jobs-to-be-done
| Persona | Jobs |
|---|---|
| Traffic authority operator (RTC/DISCOM/NHAI-style) | See live risk, verify incidents, approve dispatch recommendation, audit |
| Emergency dispatcher | One screen from verified incident to ambulance assignment to closure |
| Paramedic / ambulance crew | Active-case console with navigation + patient-ish summary (no PHI in v1) |
| Driver (opt-in, consented) | Hazard alerts, SOS button, contribute anonymous vehicle telemetry |
| System admin | Users, roles, settings, integration health |

## 3. Scope — v1.0 (this release)
1. **RoadSense** — corridor risk scoring (deterministic RiskCast baseline) + factor-labelled advisory speeds.
2. **Near-Miss Memory** — conflict event logging, TTC/PET, hotspot weight, repeat-location learning.
3. **ImpactGuard** — crash state machine SUSPECTED→…→RESOLVED with human-in-the-loop verification.
4. **LifeBridge** — ambulance × hospital suitability (haversine fallback, labeled `fallback-haversine`), dispatch lifecycle.
5. **Authority dashboards** — overview, live monitoring (WS), risk map, analytics, incidents console, emergency response, ambulances, hospitals, alerts, sensors, system health, users, audit, simulation centre.
6. **Driver PWA page** — consent-first anonymous mode.
7. **Emergency console** — full-screen dispatcher/paramedic view.
8. **Simulation engine** — 8 deterministic scenarios; every row labelled `simulated`.
9. **Hardware package** — reference firmware/gateway/protocol (not hardware-tested).

## 4. Out of scope (explicitly)
- Automatic dialing/calling of emergency services (112). Human dispatch only.
- Enforcement, fines, licence penalties. Advisory signage only.
- Real-time video analytics at scale (adapter exists; single fixed camera reference only).
- Certified medical device functionality.
- Guaranteed crash prediction (impossible; we ship calibrated *heuristics* + honest docs).

## 5. Success criteria for demo
- 8 scenarios run end-to-end via API/UI; verification requires 2 independent signals or operator.
- Every metric carries provenance (`raw_source` / `measurement_note`).
- Fresh-clone setup ≤ 15 minutes via `scripts/setup.sh`.

## 6. Constraints
- Zero proprietary map data; OpenStreetMap-compatible (OSRM optional, fallback haversine core).
- No secrets in repo; no runtime network dependency in demo.
- Legal: no government endorsement claim; not for enforcement; consent required for driver telemetry.
