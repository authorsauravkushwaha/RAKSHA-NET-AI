# IoT Integration — pointers

The runnable reference implementation of the gateway and firmware lives in
[`hardware/`](../hardware/) (single source of truth). This directory exists for
the recommended repository layout:

- `iot/firmware/` → symlink-style pointer note: see `hardware/esp32-firmware/`
- `iot/gateway/` → see `hardware/raspberry-pi-gateway/`
- `iot/mqtt/` → topic + payload contract: `hardware/sensor-protocol.md`
- `iot/simulators/` → the backend simulation engine (`backend/app/services/simulation.py`)
  and offline generators in `simulation/generators/` are the "virtual gateway fleet".

## Protocol summary
JSON over MQTT 3.1.1, QoS1, topics `rakshanet/<site_id>/<node_id>/telemetry|health|event`.
Backend ingest fallback: `POST /api/v1/telemetry` (raw_source `real|simulated|uploaded|estimated`).

## Why MQTT + SQLite buffer
Roadside connectivity is unreliable in rural corridors; at-least-once delivery with a
durable local ring buffer preserves events through outages (see Scenario 7).
