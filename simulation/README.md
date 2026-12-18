# Simulation Engine

Two layers:

1. **In-app scenario engine** — `backend/app/services/simulation.py`. Eight deterministic,
   repeatable scenarios (see `docs/demo-script.md`). Started via
   `POST /api/v1/simulation/start {scenario, speed}` or the dashboard Simulation Centre.
   Writes real rows through real services; everything is tagged `simulated`.

2. **Offline generators** (this directory) — produce JSONL fixtures for tests,
   load experiments and offline replay via `POST /api/v1/telemetry` (`raw_source=uploaded`).

## Scenarios
| # | id | What happens |
|---|---|---|
| 1 | `normal_highway` | Free-flow traffic, low risk, no alerts (control case) |
| 2 | `overspeed` | Vehicle exceeds limit; RiskCast warns; driver-audience alert |
| 3 | `rain_curve` | Rain + sharp curve; advisory speed drops with factor list |
| 4 | `near_miss` | TTC conflict; Near-Miss Memory stores event; hotspot weight grows |
| 5 | `crash` | decel + impact → VERIFIED → DISPATCH_PENDING + LifeBridge recommendation |
| 6 | `emergency_routing` | AMB-02 excluded (blocked); suitability picks ambulance + trauma facility |
| 7 | `network_failure` | Gateway offline; edge buffering; queued msgs sync on restore |
| 8 | `false_alarm` | SUSPECTED from single signal; human rejects → FALSE_ALARM (audit trail) |

## Fixtures
`fixtures/demo-corridor.json` — seed geography. `generators/telemetry_fuzzer.py` — streams synthetic telemetry JSONL.
`events/` — captured example event sequences for replay/tests.

**Honesty:** fixtures and generators produce synthetic data for workflow testing only.
They are not measurements and must never be cited as evidence of real-world performance.
