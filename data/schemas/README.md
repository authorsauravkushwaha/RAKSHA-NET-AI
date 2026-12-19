# Schemas
The authoritative schema lives in the backend models (`backend/app/models/`). This directory documents
the wire contracts and rules of engagement for external contributors.

- `telemetry-event.schema.json` — sensor → backend payload
- `crash-incident.schema.json` — verification state machine
- In-vehicle edge event contract (authoritative, language-agnostic): `vehicle/spec/vehicle-telemetry.schema.json`. MQTT topics: `rakshanet/<segment_code>/<unit_code>/telemetry` (QoS1); HTTPS fallback `POST /api/v1/telemetry`; liveness `POST /api/v1/sensors/heartbeat`.

**Provenance contract (non-negotiable):** every telemetry/event row carries
`raw_source ∈ {real, simulated, uploaded, estimated}`; analytics must filter or label accordingly.
