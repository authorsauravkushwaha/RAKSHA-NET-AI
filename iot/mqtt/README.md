# MQTT / payload contract
Authoritative contract: `vehicle/spec/vehicle-telemetry.schema.json` (language-agnostic).
Validate any emission with `vehicle/conformance/check.py`. Topics:
`rakshanet/<segment_code>/<unit_code>/telemetry` (QoS1) and `.../health`. HTTPS
fallback: `POST /api/v1/telemetry`; liveness `POST /api/v1/sensors/heartbeat`.
