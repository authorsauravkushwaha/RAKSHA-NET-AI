# 15-Minute Judge Demo Script
**Preconditions:** backend on :8000, frontend on :5173, DB seeded (scripts/setup.sh does both).
**Credentials (simulation only, public by design):**
- Authority: `authority@raksha-net.demo` / `Authority@Raksha123`
- Emergency dispatcher: `dispatcher@raksha-net.demo` / `Dispatcher@Raksha123`
- Driver: `driver@raksha-net.demo` / `Driver@Raksha123`

## Flow (timings approximate)
0:00 — **Hook**: "170,000 lives a year on Indian roads. Reactive response isn't enough."
0:30 — **Overview page**: live risk map, incidents_window, ambulances_available — note the `simulated` provenance badges.
1:30 — **Live Monitoring (WS)**: telemetry stream ticking; call out raw_source labels.
3:00 — **Simulation Centre → run `rain_curve`**: rain + curve; open the segment; show advisory speed drop with factor list (curvature, rain, surface).
4:30 — **Analytics**: risk distribution, incidents trend; point at `measurement_note`.
5:30 — **Simulation Centre → `near_miss`**: Near-Miss Memory list grows; explain TTC/PET in one sentence.
6:30 — **Simulation Centre → `crash`** (ImpactGuard): watch SUSPECTED → VERIFIED (two signals) → DISPATCH_PENDING.
8:00 — **Emergency Response page**: LifeBridge recommendation (ambulance × hospital suitability 0.92), ETA, route (labelled `fallback-haversine` unless OSRM live). Assign ambulance.
9:00 — **Emergency Console**: switch to dispatcher full-screen; show verify/false-alarm buttons and audit capture.
10:30 — **False alarm path**: run `false_alarm`; click "Reject — false alarm"; show audit log entry; terminal state.
12:00 — **Driver app**: log in as driver; show consent toggles + SOS button (do not press-and-hold; describe).
13:00 — **In-vehicle software story** (30 s): RAKSHA-NET now runs as software on a car's onboard compute — the `vehicle/` SDK (Python/C/TypeScript) reads GPS/IMU + OBD-II/CAN and streams privacy-safe telemetry to the backend via `POST /api/v1/telemetry`; enrollment is `scripts/vehicle/provision_vehicle.sh` (no flashing). "Reference SDK + contract, not field-tested; the demo fleet is 100% simulated."
13:45 — **Honesty close**: what we do NOT do (no auto-dial, no enforcement, no fake metrics), what we need next (pilot, IRB, calibrated sensors).
15:00 — Q&A.

## If asked "is this real?"
"No. Every number on screen is simulated and labelled. The value is the decision-support loop, proven end-to-end, with honesty rails built in."
