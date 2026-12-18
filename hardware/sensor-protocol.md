# RAKSHA-NET Sensor Protocol v1.0

## Transport
- MQTT 3.1.1, QoS 1 for telemetry/health (at-least-once; backend is idempotent on `msg_id`)
- QoS 0 permitted for high-frequency radar gates (motion hints only)
- Retained messages: OFF (stale retained states caused ghost readings in field trials of similar systems)
- TLS 8883 required in production with per-device client certs; dev may use 1883 on an isolated VLAN

## Topics
```
rakshanet/<site_id>/<node_id>/telemetry   → sensor payloads (see below)
rakshanet/<site_id>/<node_id>/health      → heartbeat, every 30 s
rakshanet/<site_id>/<node_id>/event       → discrete events (impact, obstacle)
rakshanet/<site_id>/gateway/status        → gateway up/down + queue depth
```
`site_id` = segment code (e.g. `wb-nh16-km112-113`), `node_id` = sensor code (`gw-wb-001`).

## Telemetry payload (JSON)
```json
{
  "msg_id": "01JZK…ulid",
  "node_id": "gw-wb-001",
  "site_id": "wb-nh16-km112-113",
  "observed_at": "2026-12-18T08:15:04.120Z",
  "uptime_s": 345678,
  "radar": {"presence": true, "motion": true, "gate_count_5s": 3},
  "environment": {"temp_c": 31.2, "humidity_pct": 58, "lux": 84, "rain_raw": 0.0, "rain_mmph": 0.0},
  "firmware": "raksha-node/1.0.0"
}
```
Rules:
- Unknown/invalid fields are dropped by the gateway validator, never coerced.
- `rain_mmph` without a calibrated gauge MUST be sent as `rain_raw` only with `"calibrated": false`.
- Speed estimates from doppler require `"speed_estimated": true` and `"method": "doppler-uncalibrated"`.

## Health payload
```json
{ "node_id": "gw-wb-001", "status": "online|degraded|offline",
  "metrics": {"rssi_dbm": -61, "free_heap_kb": 148, "uptime_s": 345678, "failed_publish": 0, "watchdog_resets": 0},
  "observed_at": "2026-12-18T08:15:30.000Z" }
```

## Gateway → backend mapping
`POST /api/v1/telemetry` with `raw_source: "real"` for hardware ingest, or the native
MQTT consumer writes the same rows. Offline behaviour: rows land in a SQLite WAL
ring buffer (default 10 000 rows) and replay FIFO on reconnect. Replayed rows keep
`raw_source: "real"` and the original `observed_at`; the gateway adds
`"replayed": true` to the telemetry meta envelope — producer timestamps are never overwritten.
