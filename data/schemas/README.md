# Schemas
The authoritative schema lives in the backend models (`backend/app/models/`). This directory documents
the wire contracts and rules of engagement for external contributors.

- `telemetry-event.schema.json` — sensor → backend payload
- `crash-incident.schema.json` — verification state machine
- See `hardware/sensor-protocol.md` for MQTT topics and QoS.

**Provenance contract (non-negotiable):** every telemetry/event row carries
`raw_source ∈ {real, simulated, uploaded, estimated}`; analytics must filter or label accordingly.
