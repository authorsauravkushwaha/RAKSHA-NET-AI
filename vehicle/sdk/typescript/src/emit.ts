/**
 * Emit sample vehicle telemetry payloads (one JSON per line) for the conformance
 * checker. Mirrors what the Python/TypeScript agents produce at runtime.
 *   npx ts-node src/emit.ts 5   (or: npm run emit)
 */
import { buildVehicleTelemetry, toJson } from "./protocol";

const n = parseInt(process.argv[2] ?? "3", 10);
const now = new Date().toISOString().replace(/\.\d{3}Z$/, "Z");

const samples = [
  {
    sensor_code: "VEH-TS-001", vehicle_track_id: "trip-ts-a", event_type: "speeding",
    raw_source: "real", observed_at: now, speed_kmh: 92.0, heading_deg: 90, lat: null, lng: null,
    vehicle_type: "car", method: "obd-can", calibration_ref: "CAL-2026-12-001",
    vehicle_id: "veh-anon-ts", trip_id: "trip-ts-a", accel_g: -0.3,
  },
  {
    sensor_code: "VEH-TS-002", vehicle_track_id: "trip-ts-b", event_type: "vehicle",
    raw_source: "estimated", observed_at: null, speed_kmh: null, heading_deg: null,
    lat: 22.3358, lng: 87.3239, vehicle_type: "truck", method: "gps-imu",
    calibration_ref: "CAL-X", vehicle_id: "veh-anon-ts2", trip_id: null, accel_g: null,
  },
];

for (let i = 0; i < n; i++) {
  const s = samples[i % samples.length];
  const doc = buildVehicleTelemetry(s);
  process.stdout.write(toJson(doc) + "\n");
}
