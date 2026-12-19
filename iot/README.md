# IoT / In-Vehicle Integration — pointers

RAKSHA-NET is fully software. The "edge" is now **in-vehicle software**: a car's
onboard compute runs the RAKSHA-NET agent and streams telemetry to the backend. The
runnable reference for that agent lives in [`vehicle/`](../vehicle/) (single source
of truth). This directory exists for the recommended repository layout and to point
at the right file.

- `iot/firmware/` → the in-vehicle **software** SDK (no flashing): `vehicle/sdk/` — Python, C, and TypeScript references.
- `iot/gateway/` → the in-vehicle agent as an edge gateway: `vehicle/sdk/python/vehicle_sdk/agent.py` (`VehicleAgent` + `OfflineQueue` store-and-forward).
- `iot/mqtt/` → topic + payload contract: `vehicle/spec/vehicle-telemetry.schema.json` (language-agnostic), enforced by `vehicle/conformance/check.py`.
- `iot/simulators/` → the backend simulation engine (`backend/app/services/simulation.py`) and offline generators in `simulation/generators/` are the "virtual fleet".

## Protocol summary
JSON over HTTPS (`POST /api/v1/telemetry`) or MQTT 3.1.1, QoS1, topic
`rakshanet/<segment_code>/<unit_code>/telemetry`. `raw_source` ∈
`real|estimated|uploaded`. Liveness: `POST /api/v1/sensors/heartbeat`.

## Why MQTT + offline queue
In-car connectivity drops in rural corridors; at-least-once delivery with the agent's
`OfflineQueue` (exponential back-off, ring buffer) preserves events through outages.
