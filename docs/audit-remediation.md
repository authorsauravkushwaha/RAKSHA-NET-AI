# Audit remediation log — 100 findings (2026-12-19)

This document answers the 100-item weakness list, one item at a time. It records
**what was changed in code**, **what remains open**, and **why**. Nothing here is
a claim of field performance: the field-evidence items (section A and most of F)
cannot be closed by writing code, and they are marked accordingly.

Status legend

| Status | Meaning |
|---|---|
| **FIXED** | Defect corrected in this repository, with a test or a code path that enforces it. |
| **IMPROVED** | Materially better and honest about the limits; full closure needs external data/partners. |
| **DOCUMENTED** | Behaviour is intentional and now stated precisely; no code change is appropriate. |
| **OPEN** | Requires field deployment, a partner integration, a regulator or a third party. |

Verification: backend `pytest` **123 passed**, frontend `vitest` **17 passed**,
`alembic check` reports no drift, `npm run lint` and `npm run build` pass,
`pip-audit` and runtime `npm audit` are clean.

---

## A. Real-world evidence (1–12) — OPEN by definition

These items ask for evidence that does not exist yet. They are **not** code
defects, and the correct response is to stop implying otherwise. Every API
response that touches them now carries a provenance label, and
`/api/v1/analytics/provenance` reports `field_data_present: false` until a real
instrument contributes data.

| # | Finding | Status | What is true today / what would close it |
|---|---|---|---|
| 1 | No field data records | OPEN | `provenance` endpoint reports measured vs simulated per table. Close: one calibrated instrument + a `raw_source=real` ingest with calibration reference (path already enforced). |
| 2 | No completed highway pilot | OPEN | `docs/pilot-protocol.md` defines the trial; no site has run it. |
| 3 | No demonstrated accident reduction | OPEN | Requires a controlled before/after study with a crash registry. The system makes no such claim anywhere. |
| 4 | No real-world predictive validation | OPEN | See B (18). Model card states `validated_on_real_data: false`. |
| 5 | No calibrated speed deployment | OPEN | Provenance contract refuses uncalibrated "real" speeds (tested). |
| 6 | CCTV integration unproven | OPEN | `sensors` supports camera type; no fixed-camera vendor integration exists. |
| 7 | No deployed in-vehicle install | OPEN | SDK has simulation + conformance evidence only (`vehicle/`). |
| 8 | No live roadside sensor network | OPEN | Simulator + MQTT adapter exist; no installed network. |
| 9 | No ambulance operator integration | OPEN | Fleet location is operator-entered/simulated. |
| 10 | No live hospital feed | OPEN | Capacity fields now exist with `availability_source`; feed integration is partner work. |
| 11 | No dispatcher field trial | OPEN | Workflow is validated in tests only. |
| 12 | Regulatory/ethics approval outstanding | OPEN | Checklist in `docs/production-readiness.md` still lists DPIA, consent validation and independent review. Consent ledger now exists to support it. |

---

## B. AI and predictive intelligence (13–27)

| # | Finding | Status | Change |
|---|---|---|---|
| 13 | RiskCast is rule-based | **DOCUMENTED** | The rule engine is the declared operational v1 (`riskcast-baseline-2.0`). It is no longer implied to be ML; `/risk/history` returns the exact weights, thresholds and env breakpoints used. |
| 14 | Experimental ML is not the operational predictor | **DOCUMENTED** | Explicit separation: `ai-engine/training/` is research; the backend never loads it. Model card says so. |
| 15 | Only synthetic training data | **IMPROVED** | Training now samples a documented generative crash-propensity process (region baselines, friction-limited braking, sight deficit, exposure, 5 % label noise). Still synthetic — and labelled as such. |
| 16 | Circular evaluation | **FIXED** | Labels no longer come from the rule engine. CI asserts `label_source` states "NOT produced by the rule engine". |
| 17 | Misleading F1 | **FIXED** | Metrics renamed and qualified: ROC AUC, average precision, Brier, ECE, F1 **with split description** and `validated_on_real_data: false`. The downside is visible: F1 dropped from the old 0.8846 to ~0.70 on held-out data — that is the honest number. |
| 18 | No external validation | **IMPROVED** | Synthetic "external" validation: train on regions A+B, calibrate/threshold on C, evaluate on held-out D. Real external data still required. |
| 19 | Manually selected weights | **IMPROVED** | Weights are configuration (`RISK_WEIGHT_OVERRIDES`), versioned in every assessment. Empirical calibration remains open. |
| 20 | Arbitrary category boundaries | **IMPROVED** | Thresholds are settings; categories now derive from the continuous index. Outcome validation remains open. |
| 21 | Risk-score saturation | **FIXED** | `raw_score` preserves the unbounded additive index plus a continuous intensity term; `risk_score` stays clamped only for display. Extreme scenarios now order correctly (tested). |
| 22 | Uncalibrated confidence | **FIXED** | `confidence` is derived from evidence completeness, provenance reliability, speed uncertainty and sensor count. `risk_probability` is a monotone transform flagged `probability_calibrated=false` unless a fitted curve is supplied via `RISK_CALIBRATION_PATH`. |
| 23 | Simplistic advisory speed | **FIXED** | Advisory speed = min(limit, lateral-friction curve limit, sight/stopping-distance limit) × rain/surface factors; basis is returned. |
| 24 | Floor can exceed the limit | **FIXED** | Floor is `min(10 km/h, legal limit)`; tested for limits of 5/8/10/12 km/h. |
| 25 | No braking-distance model | **FIXED** | Reaction + grade-adjusted friction/brake-limited stopping distance; obstacles are compared against it instead of a fixed 50 m. |
| 26 | No vehicle-class models | **FIXED** | Profiles for car, motorcycle, truck, bus, three-wheeler: reaction time, friction, brake decel, speed tolerance and per-factor sensitivity. |
| 27 | Universal environmental thresholds | **FIXED** | Visibility/rain/gradient/closing/near-miss breakpoints are a configurable `EnvThresholds` object (`RISK_ENV_THRESHOLDS`). |

---

## C. Near-Miss Memory Engine (28–42)

| # | Finding | Status | Change |
|---|---|---|---|
| 28 | Incorrect PET | **FIXED** | PET is computed only from observed conflict-point passage times (`vehicle_a_clear_at` → `vehicle_b_passage_at`). Distance/speed arrival gaps are returned as `arrival_gap_seconds` with an explicit "NOT a Post-Encroachment Time" note. |
| 29 | TTC thresholds reused for PET | **FIXED** | Separate scales: TTC ≤1/2/4 s and PET ≤0.5/1/2 s (tested: 0.8 s is "severe" for TTC, "high" for PET). |
| 30 | Constant-speed assumption | **FIXED** | TTC solves `d + v·t + ½a·t² = 0`. No positive root ⇒ no invented TTC. |
| 31 | No acceleration modelling | **FIXED** | `relative_accel_mps2` accepted; a braking follower now measures a longer TTC than the constant-speed model. |
| 32 | Simplified crossing geometry | **IMPROVED** | Headings are accepted and conflict geometry is no longer used to fabricate PET. True lane/path trajectories still require a map-matched input. |
| 33 | No passage timestamps | **FIXED** | `passage_at` / `clear_at` fields added to the compute contract and stored on events (`observed_at`). |
| 34 | Hardcoded confidence | **FIXED** | Confidence = completeness × exp(−σ/metric), with σ derived from position/speed/time uncertainty; basis returned. |
| 35 | Weak overtaking classification | **FIXED** | Requires heading difference, lateral offset, relative speed/deceleration and lane count. Without geometry it emits `close_pass_unclassified`, not an inferred overtake. |
| 36 | No lane-level intelligence | **IMPROVED** | Headings, lateral offset and lane count feed classification; map-matched lane IDs remain a data-source dependency. |
| 37 | No deduplication | **FIXED** | Deterministic fingerprint (segment, type, vehicle pair, device, time bucket) + API returns `duplicate: true` instead of double counting. |
| 38 | Unverified incidents affect hotspots | **FIXED** | Creation leaves the hotspot untouched; only `/verify` recomputes it. Rejected events never count. |
| 39 | No hotspot ageing | **FIXED** | Rolling 30-day window + exponential 30-day half-life decay weight. |
| 40 | Dominant event overwritten | **FIXED** | Dominant type = highest frequency across verified events in the window. |
| 41 | Hotspots too coarse | **FIXED** | Aggregation per ~250 m spatial cell (`cell_key`), so one long segment can hold several hotspots. |
| 42 | No exposure normalisation | **FIXED** | `exposure_passes` stored; `verified_rate_per_1000_passes` reported, and the API says "NOT a rate" when exposure is unknown. |

---

## D. Crash detection and verification (43–56)

| # | Finding | Status | Change |
|---|---|---|---|
| 43 | Signal independence not established | **FIXED** | Independence is per physical `device_id`; two signals from one box count once (tested). |
| 44 | No cryptographic provenance | **IMPROVED** | Device evidence supports HMAC-SHA256 signatures verified against a per-device secret registry; `REQUIRE_SIGNED_EVIDENCE` enforces it. Key provisioning/rotation per fleet is deployment work. |
| 45 | No freshness window | **FIXED** | Evidence older than `EVIDENCE_FRESHNESS_SECONDS` (default 300 s) is dropped and reported in `dropped.stale`. |
| 46 | Evidence confidence unused | **FIXED** | Noisy-OR fusion across independent sources; weak pairs no longer equal strong pairs. |
| 47 | User-supplied initial evidence | **IMPROVED** | The initial signal is recorded as ONE source with `signature_valid` and `fresh` provenance, and can never verify alone. Operator attestation remains a trust boundary (documented). |
| 48 | Resolved incidents reopenable | **FIXED** | RESOLVED/FALSE_ALARM are terminal in both the state machine and the API (409), tested. |
| 49 | State regression | **FIXED** | Operator confirmation inside the dispatch lifecycle preserves DISPATCH_PENDING/ACKNOWLEDGED/RESPONDING; `state_preserved` is returned. |
| 50 | Secondary-hazard state validation | **FIXED** | Warning requires an active incident; otherwise 409 (tested). |
| 51 | No idempotency | **FIXED** | `Idempotency-Key` on incident creation and evidence addition; same key + different body returns 422 (tested). |
| 52 | Severity starts unknown | **FIXED** | Severity is estimated from present evidence (impact + camera ⇒ major, impact ⇒ moderate, decel only ⇒ minor) with `severity_basis` recorded. |
| 53 | No victim-count estimation | **IMPROVED** | `estimated_victims` is a documented lower bound from corroborated reports/impact; it is never a guess. Reliable counts need field data. |
| 54 | No clock synchronisation | **IMPROVED** | Producer `observed_at` is required for real data, future timestamps rejected, freshness enforced; full NTP/PTP discipline is a deployment control. |
| 55 | No false-alarm performance | **IMPROVED** | `/analytics/detection-quality` reports verification ratios, rejection ratio and signature coverage — explicitly *not* measured FP/FN rates. Real rates remain OPEN (field trial). |
| 56 | Secondary-warning delivery incomplete | **DOCUMENTED** | Response lists per-channel delivery: in-app delivered, signage/MQTT explicitly "not delivered" until a controller is integrated. |

---

## E. LifeBridge emergency response (57–73)

| # | Finding | Status | Change |
|---|---|---|---|
| 57 | Fallback is not road navigation | **IMPROVED** | Circuity is configurable (`ROUTING_CIRCUITY_FACTOR`), speed comes from road class + congestion, and geometry is labelled `estimate`. |
| 58 | Fixed 45 km/h | **FIXED** | Road-class speed table × congestion factor × emergency allowance (12 km/h floor). |
| 59 | No route geometry | **FIXED** | OSRM requested with `geometries=geojson&overview=full`; fallback returns a synthetic polyline labelled `geometry_source: estimate`. |
| 60 | No real-time traffic | **IMPROVED** | Time-of-day congestion prior + explicit `congestion` input + `traffic_aware` flag. A live traffic provider is still needed. |
| 61 | No closure avoidance | **FIXED** | `closures[]` accepted; intersecting closures produce a detour multiplier and `closures_avoided`. |
| 62 | No alternative comparison | **FIXED** | Up to 4 candidates ranked with `reliability` and `relative_delay_min`. |
| 63 | Live routing optional | **DOCUMENTED** | Empty `OSRM_URL` ⇒ labelled estimates; `deploy/` includes an OSRM profile. |
| 64 | Arbitrary hospital weights | **IMPROVED** | Weights configurable/normalised (`HOSPITAL_SCORING_WEIGHTS`), versioned, and flagged `validated: false`. Clinical calibration is OPEN. |
| 65 | Unstable suitability | **FIXED** | Time score is absolute: `exp(−eta / reference_eta)`; adding a candidate no longer changes others (tested). |
| 66 | Boolean availability | **FIXED** | `ed_beds_available`, `ed_capacity`, `diversion`, `availability_source` + `PATCH /hospitals/{id}/capacity`. |
| 67 | Capability data outdated | **FIXED** | `verified_at` + freshness window; stale tags reject the facility; `PATCH .../capabilities/{cap}` re-verifies. |
| 68 | Trauma levels not portable | **FIXED** | Country-specific capability→trauma mapping (`IN`, `KE`, …); unknown category scores 0 (tested). |
| 69 | Demo hospitals not real | **DOCUMENTED** | Seeded facilities are labelled `is_simulated` / `demo_seed`; responses say so. |
| 70 | Ambulance selection too basic | **FIXED** | Capability match dominates, then ETA; stale GPS fixes are flagged (tested). |
| 71 | No live GPS feed | **OPEN** | `PATCH /ambulances/{id}/location` + history exist; fleet telemetry is a partner integration. |
| 72 | No multi-ambulance allocation | **FIXED** | `POST /emergency/allocate` — priority-ordered greedy allocation with shortfall reporting (tested). |
| 73 | No dispatch/hospital acceptance integration | **OPEN** | No two-way integration exists; assignment is simulated and labelled. |

---

## F. Hardware, IoT and vehicles (74–83) — mostly OPEN

| # | Finding | Status | Note |
|---|---|---|---|
| 74 | Roadside hardware removed | **DOCUMENTED** | Architecture is in-vehicle; `iot/` explains the change. |
| 75 | No physical roadside prototype | OPEN | — |
| 76 | No digital warning-sign hardware | OPEN | Secondary-hazard response states signage is not delivered. |
| 77 | Vehicle software not field-proven | OPEN | Conformance + simulation only. |
| 78 | OBD-II/CAN vehicle-dependent | DOCUMENTED | Signal mapping is per vehicle; SDK exposes a source interface. |
| 79 | Speed accuracy limited | DOCUMENTED | Radar/GNSS is not automatically a calibrated measurement; provenance contract enforces it. |
| 80 | No calibration registry | IMPROVED | `raw_source=real` requires `meta.calibration_ref`; the app cannot verify the certificate itself (documented). |
| 81 | Provenance depends on attestation | DOCUMENTED | Recorded as an attestation with audit trail (`telemetry.ingest_real`). |
| 82 | Weak device identity binding | **FIXED** | Per-device secret provisioned once (`SHA-256` digest stored); posts naming that sensor must present `X-Device-Secret` (tested: 403 without it). |
| 83 | No automotive certification | OPEN | Functional safety / cybersecurity assessment not performed. |

---

## G. Architecture and scalability (84–91)

| # | Finding | Status | Change |
|---|---|---|---|
| 84 | Too many database technologies | **DOCUMENTED** | Postgres is the system of record; Redis is required; Mongo/Cassandra/Neo4j/Elasticsearch are optional adapters, disabled unless configured. Consolidation roadmap is in `docs/architecture-data-tiers.md`. |
| 85 | Integrations unverified | **IMPROVED** | Each adapter reports its mode on health; CI still exercises real Postgres+Redis only. Optional-store servers remain a deployment verification step. |
| 86 | PostGIS underutilised | **IMPROVED** | Composite query indexes added; `deploy/postgis/spatial.sql` adds geometry + GiST indexes for deployments that want true spatial queries. Portable lat/lng stays the default for SQLite tests. |
| 87 | No event streaming | **DOCUMENTED** | MQTT + local WAL; Kafka/Pulsar intentionally not implemented at this scale. |
| 88 | Simulation state process-local | **DOCUMENTED** | Single-process by design; distributed coordination would need a queue + leader election. |
| 89 | Analytics filtering in Python | **FIXED** | Provenance uses SQL `GROUP BY`; latest-per-segment risk is now one greatest-n-per-group query instead of N+1. |
| 90 | Large-scale telemetry unproven | **IMPROVED** | Composite `(segment, observed_at)` index + a repeatable benchmark script (`scripts/bench/telemetry_scale.py`). A 1M-row measured report is still OPEN. |
| 91 | Pages is not the product | **DOCUMENTED** | README states the Pages site is a static proposal; the app must be run or deployed. |

---

## H. Security, performance, docs, project management (92–100)

| # | Finding | Status | Change |
|---|---|---|---|
| 92 | No DR process | **IMPROVED** | `scripts/dr/restore_drill.sh` performs a backup → restore → row-count verification and exits non-zero on mismatch; a signed drill record is still required. |
| 93 | Audit logs not tamper-evident | **FIXED** | Hash-chained audit log (`prev_hash`/`entry_hash`) + `GET /api/v1/admin/audit/verify`; tampering is detected in tests. External WORM anchoring remains documented as future work. |
| 94 | Consent enforcement incomplete | **FIXED** | Append-only `consent_records` ledger + `GET/POST /users/me/consent`; changes are audited (tested). |
| 95 | JWT in localStorage | **FIXED** | Access token is memory-only; refresh token is an httpOnly, SameSite=Strict cookie scoped to `/api/v1/auth`. Frontend tests assert localStorage stays empty. |
| 96 | No independent penetration test | OPEN | Engineering self-review only; third-party test not performed. |
| 97 | No dependency auditing | **FIXED** | CI job runs `pip-audit` and `npm audit --omit=dev --audit-level=high` as blocking gates (both currently clean). |
| 98 | Frontend lint unreliable | **FIXED** | ESLint 8 + TypeScript parser + react-hooks declared as dev deps, `.eslintrc.cjs` committed, `|| true` removed, lint is a blocking CI step. |
| 99 | Documentation inconsistency | **FIXED** | README counts updated (123 backend / 17 frontend), SECURITY.md rewritten to match implemented controls, and a root `LICENSE` (MIT) added with a safety notice. |
| 100 | CI failing | **FIXED** | Root causes: (a) hardcoded `/home/user/RAKSHA-NET-AI` path in `test_vehicle_agent_e2e.py` → resolved from the file; (b) missing `vehicle/sdk/typescript/package-lock.json` → lockfile committed; (c) `tsc --noEmit` before `node dist/emit.js` → build now emits; (d) host port 443 conflict → edge ports are `EDGE_HTTP_PORT`/`EDGE_HTTPS_PORT` (CI uses 8080/8443). |

---

## What this pass deliberately did **not** do

- It did not invent field results, pilot data or partner integrations.
- It did not switch the operational risk engine to the experimental ML model —
  doing so without validation would make the system less honest, not better.
- It did not fabricate calibrated crash probabilities. Calibration is opt-in
  (`RISK_CALIBRATION_PATH`) and its metadata states whether it was fitted on real
  data.
- It did not claim the remaining OPEN items are engineering-complete.

## Reproducing the evidence

```bash
# backend
cd backend && python -m pytest -q                 # 123 passed
python -m alembic upgrade head && python -m alembic check   # no drift

# frontend
cd frontend && npm ci && npm run lint && npm test && npm run build   # 17 passed

# research pipeline (de-circularised, held-out region D)
python ai-engine/training/train_risk_model.py --smoke --out /tmp/riskcast

# security gates
pip-audit -r backend/requirements.txt
cd frontend && npm audit --omit=dev --audit-level=high
```
