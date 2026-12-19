# RAKSHA-NET In-Vehicle SDK — OEM Porting Guide

**Goal of the pivot.** RAKSHA-NET is now *fully software*. "Installing it into the
upcoming cars" means deploying the in-vehicle agent on a car's existing onboard
compute (head unit, telematics box, or fleet gateway) and streaming its telemetry
to the RAKSHA-NET backend. There is **no firmware and no flashing step** — the car
already runs software; we add a small, well-defined edge agent.

This guide tells an OEM or integrator how to port the agent to a new vehicle
platform while preserving the platform's data-honesty and privacy guarantees.

---

## 1. The contract is language-agnostic

Everything is anchored to one JSON-Schema document:

```
vehicle/spec/vehicle-telemetry.schema.json
```

It defines the **vehicle edge event** — one observation from one vehicle. The car's
compute emits these events; the backend ingests them. As long as your port emits
documents that validate against this schema, it is RAKSHA-NET-compatible.

There are three reference implementations of the *same* builder logic — pick the one
that matches your onboard runtime:

| SDK | Where | Use when |
|---|---|---|
| Python | `vehicle/sdk/python/` | Linux/AGL head units, telematics gateways, fast prototyping |
| C / C++ | `vehicle/sdk/c/vehicle_protocol.h` (header-only) | Bare-metal MCUs, AUTOSAR-adjacent C runtimes, tight memory |
| TypeScript | `vehicle/sdk/typescript/` | Node-based gateways, webviews, TypeScript telematics stacks |

All three emit byte-identical event shapes. A **conformance checker**
(`vehicle/conformance/check.py`, stdlib-only) validates payloads from any language,
so you can prove a new port agrees with the references before it ever touches the
provenance ledger.

```bash
# Validate emitted payloads (one JSON event per line)
python3 vehicle/conformance/check.py payloads.jsonl
```

---

## 2. The event shape (what you emit)

Required top-level keys (see schema for full rules):

| Key | Type | Notes |
|---|---|---|
| `sensor_code` | string | The registered `vehicle`-type sensor for this unit (≥2 chars) |
| `event_type` | enum | `vehicle`, `speeding`, `braking`, `harsh_braking`, `obstacle`, `weather`, `impact`, `near_miss`, `hazard` |
| `raw_source` | enum | `real` (calibrated instrument) \| `estimated` \| `uploaded` |
| `observed_at` | ISO-8601 UTC | Producer timestamp — **required for `raw_source=real`** |
| `meta` | object | must contain `method`, `calibration_ref`, `source: "in-vehicle-sdk"` |
| `vehicle_track_id` | string | **anonymous** per-trip token — never a plate/VIN |
| `vehicle_type` | enum | `car`, `truck`, `bus`, `motorcycle`, `auto`, `bicycle`, `unknown` |
| `speed_kmh`, `heading_deg`, `lat`, `lng` | number \| null | omit (null) when not measured |
| `meta.vehicle_id` | string | **hashed, non-reversible** token — never raw VIN/plate |
| `meta.trip_id` | string | optional correlation id |
| `meta.accel_g` | number | optional lateral/longitudinal acceleration |

Two provenance-safe timestamp modes:
- `observed_at` (preferred) — the device's best UTC clock reading.
- `clock_unsynced: true` — allowed only for non-`real` sources when the clock is
  not yet synchronized (e.g. cold boot before NTP).

`raw_source=real` is **strict**: it requires `observed_at` + a `meta.method` from the
allowed set + `meta.calibration_ref`, and the backend audits the row to the attesting
user. Uncalibrated estimates must use `raw_source=estimated`.

---

## 3. Honesty & provenance rails (do not weaken these)

These are enforced at the **backend** and must also be honoured by the agent:

1. **No simulated data masquerades as field measurement.** If a signal is not
   measured by a calibrated source, it is `estimated`, not `real`.
2. **`raw_source=real` needs provenance.** Missing `observed_at`, `meta.method`, or
   `meta.calibration_ref` → the backend returns 422 and the row never lands.
3. **Field data is an attestation.** Every `real` row is written to the audit log
   against the user/device that vouched for it; `GET /analytics/provenance` exposes
   `field_data_present` and never merges measured with simulated counts.
4. **No safety/crash/casualty claim without a real pilot.** The agent measures and
   reports; it does not assert crash outcomes. A claim of safety impact requires the
   field-pilot procedure in `docs/pilot-protocol.md`.

Run the conformance checker in CI on every payload your port emits.

---

## 4. Privacy rules (enforced by the agent, not just the backend)

| Rule | How |
|---|---|
| No plate / VIN / face leaves the device | `vehicle_track_id` is an anonymous per-trip token; `meta.vehicle_id` is a hashed, non-reversible token. Never put a readable plate or VIN in any field. |
| Location is optional and blurrable | Set `lat`/`lng` to `null` in privacy mode (the agent supports a `privacy_mode` flag). Only send coarse location unless the use case and permission require more. |
| Provenance, not identity | `raw_source`, `meta.method`, `meta.calibration_ref` trace *how* a number was produced — they never carry a person. |
| Minimal retention | Emit events, not a video/audio stream. No images are transmitted. |

The reference `build_vehicle_telemetry(...)` omits numeric fields that are `None`/NaN,
and the agent's `privacy_mode` nulls `lat`/`lng`. Keep that behaviour in your port.

---

## 5. Porting to a new OEM / vehicle platform

### Step 1 — Register the unit (software enrollment, no flashing)
Use `scripts/vehicle/provision_vehicle.sh` to mint the device identity and register
the car's compute as a `sensor_type=vehicle` sensor. It writes a `vehicle.conf` the
agent reads at boot and runs a local conformance self-check.

```bash
bash scripts/vehicle/provision_vehicle.sh \
  --auth-token "$RAKSHA_AUTH_TOKEN" \
  --code VEH-OEM-001 --name "OEM X sedan IVU" \
  --segment WB-NH16-KM112-113 --real
```

### Step 2 — Implement a `SignalSource`
Read the car's own signals and map them to the event shape:

- **OBD-II / CAN bus** → `ObdCanSource` (speed, RPM, throttle, DTCs). Use `method: obd-can`.
- **GPS + IMU** → `GpsImuSource` (position, heading, accel). Use `method: gps-imu`.
- **V2X / radar** → map to `event_type` (`near_miss`, `obstacle`, `hazard`).

If you write a new language binding or a new signal reader, mirror the builder in
`vehicle/sdk/c/vehicle_protocol.h` / `vehicle/sdk/typescript/src/protocol.ts`: NAN/null
fields are omitted, strings are length-bounded, and overflow returns a clear error
(the C builder returns 0 on overflow).

### Step 3 — Choose a transport
- `HttpsTransport` — `POST /api/v1/telemetry` (default, simplest).
- `MqttTransport` — `rakshanet/<segment>/<unit>/telemetry` (QoS1) for bandwidth-constrained links.
Both feed the same provenance gate. The agent keeps an `OfflineQueue` with exponential
back-off (`backoff_ms`) so events survive outages (store-and-forward ring buffer).

### Step 4 — Heartbeat
The agent calls `POST /api/v1/sensors/heartbeat` with `metrics.sensor_code` so the
fleet shows liveness (`online` / `degraded` / `offline`) in the control UI.

### Step 5 — Conformance + CI
Emit a sample and run the checker; wire it into CI (see `.github/workflows/ci.yml`
`vehicle-sdk` + `vehicle-schema` jobs). Only ship a port whose payloads pass.

---

## 6. Running the references

**Python**
```bash
cd vehicle/sdk/python
python -m pytest tests/ -q          # 9 passing
python emit_samples.py 3 > out.jsonl # sample conformant payloads
```

**C / C++**
```bash
cd vehicle/sdk/c
g++ -std=c++11 -Wall -Wextra -Werror -O2 -fsanitize=address,undefined \
    -o /tmp/vp_test test_vehicle_protocol.cpp && /tmp/vp_test
```

**TypeScript**
```bash
cd vehicle/sdk/typescript
./node_modules/.bin/tsc -p tsconfig.json --noEmit
node dist/emit.js 3 > out.jsonl
```

---

## 7. What this is NOT

- It is **not** firmware and performs **no flashing**. The car's compute runs the agent
  like any other app/service.
- It does **not** access driver identity, plates, or faces.
- It does **not** make safety claims. It streams measurements under a provenance contract;
  safety conclusions require the field-pilot procedure.

See `docs/pilot-protocol.md` for turning measurements into attested field data, and
`DEVELOPMENT_STATUS.md` for current verification status.
