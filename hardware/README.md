# RAKSHA-NET AI — Hardware Integration Package

Reference hardware for a single monitored rural-road segment. **Nothing in this
directory has been flashed to physical hardware by the authors.** Firmware is
written against published ESP32/Arduino-core APIs and MQTT semantics; it must be
bench-tested on the actual board before any field deployment. The software
platform works fully without this hardware via the simulation engine.

## Reference bill of materials
See [BOM.md](BOM.md). Prototype vs. optional vs. future-integration parts are
clearly separated there.

## Architecture
See [architecture.md](architecture.md) for the sensing chain:

```
[Edge node: ESP32]  reads radar / env / camera-presence  → MQTT publish (QoS1)
[Gateway: Raspberry Pi] subscribes, validates, buffers (SQLite), forwards
        ↕ offline? queue locally, replay on reconnect
[RAKSHA-NET backend] telemetry ingest → risk engine → dashboards / alerts
```

## Directory map
| Path | Purpose |
|---|---|
| `esp32-firmware/` | Arduino-core firmware for the sensor node (MQTT telemetry, reconnect, watchdog, health beacon) |
| `raspberry-pi-gateway/` | Python gateway: MQTT subscribe → validate → SQLite buffer → backend forward → heartbeat |
| `wiring-diagram.svg` | Wiring of the reference prototype (edit before building) |
| `sensor-protocol.md` | Telemetry topic schema, payload contract, QoS, retention |
| `safety-notes.md` | Electrical, mounting, weather, privacy and legal safety notes |
| `architecture.md` | Data-flow and failure-mode design |
| `BOM.md` | Component list with indicative pricing (verify before procurement) |

## What is simulated vs. real
| Component | Status |
|---|---|
| Sensor readings in the demo | **Simulated** by `simulation/` scenarios and the backend seed |
| Firmware logic | Written, code-reviewed by inspection only — **not hardware-tested** |
| MQTT topics/payloads | Implemented in `sensor-protocol.md`; backend accepts `POST /api/v1/telemetry` as a universal fallback |
| Radar target | Reference: 24 GHz microwave radar (e.g. RCWL-0516-class presence radar or HB100-class doppler). Accuracy claims require calibration |
| Camera | Optional; CV pipeline lives in `ai-engine/computer_vision/` (OpenCV), untested on roadside footage |

## Zero-hardware path
Everything works without this package: `./scripts/run-demo.sh` boots backend +
frontend with simulated gateways (`GW-WB-*`). Hardware arrives in three stages:
(1) bench prototype of one node, (2) one instrumented segment, (3) multi-segment pilot.
