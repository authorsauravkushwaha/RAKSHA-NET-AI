/**
 * RAKSHA-NET in-vehicle telemetry protocol — TypeScript reference.
 *
 * Emits the same contract as the Python and C references
 * (vehicle/spec/vehicle-telemetry.schema.json). Keep the three in lockstep:
 * vehicle/conformance/check.py validates all of them.
 */

export const VERSION = "vehicle-sdk/1.0.0";

export const ALLOWED_EVENT_TYPES = new Set([
  "vehicle", "speeding", "braking", "harsh_braking",
  "obstacle", "weather", "impact", "near_miss", "hazard",
]);

export const ALLOWED_METHODS = new Set([
  "obd-can", "gps-imu", "gps-probe", "lidar",
  "radar-doppler", "loop", "video-homography",
]);

export const ALLOWED_RAW_SOURCES = new Set(["real", "simulated", "uploaded", "estimated"]);
export const ALLOWED_VEHICLE_TYPES = new Set(
  ["car", "truck", "bus", "motorcycle", "auto", "bicycle", "unknown"]);

export interface Meta {
  method: string;
  calibration_ref: string;
  vehicle_id: string;
  source: string;
  trip_id?: string;
  accel_g?: number;
}

export interface VehicleTelemetry {
  sensor_code: string;
  vehicle_track_id: string | null;
  vehicle_type: string;
  speed_kmh: number | null;
  heading_deg: number | null;
  lat: number | null;
  lng: number | null;
  event_type: string;
  raw_source: string;
  observed_at: string;
  meta: Meta;
}

const PLATE_LIKE = /^[A-Z]{2}[ -]?\d{1,2}[ -]?[A-Z]{1,3}[ -]?\d{3,4}$/i;

export interface BuildOpts {
  sensor_code: string;
  vehicle_track_id: string | null;
  event_type: string;
  raw_source: string;
  observed_at?: string | null;
  speed_kmh?: number | null;
  heading_deg?: number | null;
  lat?: number | null;
  lng?: number | null;
  vehicle_type?: string;
  method?: string;
  calibration_ref?: string;
  vehicle_id?: string;
  trip_id?: string | null;
  accel_g?: number | null;
}

export function validateFields(o: BuildOpts): string[] {
  const errors: string[] = [];
  if (!o.sensor_code || o.sensor_code.length < 2) errors.push("sensor_code required (min 2 chars)");
  if (!ALLOWED_EVENT_TYPES.has(o.event_type)) errors.push(`event_type ${o.event_type} invalid`);
  if (!ALLOWED_RAW_SOURCES.has(o.raw_source)) errors.push(`raw_source ${o.raw_source} invalid`);
  if (o.raw_source === "real") {
    if (!o.observed_at) errors.push("raw_source=real requires observed_at");
    if (!o.method || !ALLOWED_METHODS.has(o.method)) errors.push("raw_source=real requires valid meta.method");
    if (!o.calibration_ref) errors.push("raw_source=real requires meta.calibration_ref");
  }
  if (o.speed_kmh != null && !(o.speed_kmh >= 0 && o.speed_kmh <= 350)) errors.push("speed_kmh out of range");
  const vt = o.vehicle_type ?? "unknown";
  if (!ALLOWED_VEHICLE_TYPES.has(vt)) errors.push(`vehicle_type ${vt} invalid`);
  if (o.vehicle_track_id && PLATE_LIKE.test(o.vehicle_track_id))
    errors.push("vehicle_track_id looks like a number plate — use an anonymous token");
  for (const [name, v, lo, hi] of [
    ["lat", o.lat, -90, 90], ["lng", o.lng, -180, 180], ["heading_deg", o.heading_deg, 0, 360],
  ] as const) {
    if (v != null && !(v >= lo && v <= hi)) errors.push(`${name} out of range`);
  }
  return errors;
}

export function buildVehicleTelemetry(o: BuildOpts): VehicleTelemetry {
  const errs = validateFields(o);
  if (errs.length) throw new Error(errs.join("; "));
  const now = new Date().toISOString().replace(".000Z", "Z").replace("+00:00", "Z");
  const meta: Meta = {
    method: o.method ?? "obd-can",
    calibration_ref: o.calibration_ref ?? "",
    vehicle_id: o.vehicle_id ?? "veh-anon",
    source: "in-vehicle-sdk",
  };
  if (o.trip_id) meta.trip_id = o.trip_id;
  if (o.accel_g != null) meta.accel_g = Math.round(o.accel_g * 1000) / 1000;
  return {
    sensor_code: o.sensor_code,
    vehicle_track_id: o.vehicle_track_id ?? null,
    vehicle_type: o.vehicle_type ?? "unknown",
    speed_kmh: o.speed_kmh == null ? null : Math.round(o.speed_kmh * 10) / 10,
    heading_deg: o.heading_deg ?? null,
    lat: o.lat ?? null,
    lng: o.lng ?? null,
    event_type: o.event_type,
    raw_source: o.raw_source,
    observed_at: o.observed_at || now,
    meta,
  };
}

export function validateVehicleTelemetry(doc: VehicleTelemetry): string[] {
  return validateFields({
    sensor_code: doc.sensor_code,
    vehicle_track_id: doc.vehicle_track_id,
    event_type: doc.event_type,
    raw_source: doc.raw_source,
    observed_at: doc.observed_at,
    speed_kmh: doc.speed_kmh,
    vehicle_type: doc.vehicle_type,
    method: doc.meta?.method,
    calibration_ref: doc.meta?.calibration_ref,
    lat: doc.lat,
    lng: doc.lng,
    heading_deg: doc.heading_deg,
  });
}

export function toJson(doc: VehicleTelemetry): string {
  return JSON.stringify(doc);
}
