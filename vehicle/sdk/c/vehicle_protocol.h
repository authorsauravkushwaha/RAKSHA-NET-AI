/*
 * RAKSHA-NET in-vehicle telemetry protocol — C reference (header-only).
 *
 * Portable, dependency-free, no malloc: suitable for an ECU/embedded target or
 * any C/C++ vehicle compute. Mirrors vehicle/spec/vehicle-telemetry.schema.json
 * and the Python/TypeScript references exactly, so a conformance check can prove
 * all three emit the same contract ("runs everywhere").
 *
 * Privacy: pass NAN for lat/lng (and "" for trip_id) to omit them; the agent
 * never writes a plate, VIN, or identity — only an anonymous trip token.
 *
 * Build returns 0 on overflow (never writes past cap).
 */
#ifndef RAKSHA_VEHICLE_PROTOCOL_H
#define RAKSHA_VEHICLE_PROTOCOL_H

#include <math.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>

/* Append s. Returns bytes written (0 if s empty), or -1 on overflow. */
static int raksha_cat(char *b, size_t cap, size_t *n, const char *s) {
    size_t full = strlen(s);
    if (full == 0) return 0;
    if (*n + 1 + full > cap) return -1;
    memcpy(b + *n, s, full);
    *n += full;
    b[*n] = '\0';
    return (int)full;
}

/* Append a JSON number, or "null" if NAN (allow_null). Returns -1 on overflow. */
static int raksha_num(char *b, size_t cap, size_t *n, double v, int dp, int allow_null) {
    char tmp[32];
    if (allow_null && isnan(v)) { raksha_cat(b, cap, n, "null"); return 0; }
    int w = snprintf(tmp, sizeof tmp, "%.*f", dp, v);
    if (w < 0) return -1;
    return raksha_cat(b, cap, n, tmp);
}

#define RAKSHA_CAT(s) do { if (raksha_cat(buf, cap, &n, (s)) < 0) return 0; } while (0)
#define RAKSHA_STR(s) do { RAKSHA_CAT("\""); RAKSHA_CAT(s); RAKSHA_CAT("\""); } while (0)

/*
 * Build one telemetry event into buf (cap bytes). Returns bytes written
 * (excluding NUL) or 0 on overflow. observed_at "" => emit clock_unsynced:true.
 */
static size_t raksha_build_telemetry(
    char *buf, size_t cap,
    const char *sensor_code, const char *vehicle_track_id, const char *vehicle_type,
    const char *event_type, const char *raw_source, const char *observed_at,
    double speed_kmh, double heading_deg, double lat, double lng,
    const char *method, const char *calibration_ref, const char *vehicle_id,
    const char *trip_id, double accel_g) {
    size_t n = 0;
    buf[0] = '\0';
    RAKSHA_CAT("{\"sensor_code\":"); RAKSHA_STR(sensor_code);
    RAKSHA_CAT(",\"vehicle_track_id\":"); RAKSHA_STR(vehicle_track_id);
    RAKSHA_CAT(",\"vehicle_type\":"); RAKSHA_STR(vehicle_type);
    RAKSHA_CAT(",\"speed_kmh\":"); if (raksha_num(buf, cap, &n, speed_kmh, 1, 1) < 0) return 0;
    RAKSHA_CAT(",\"heading_deg\":"); if (raksha_num(buf, cap, &n, heading_deg, 1, 1) < 0) return 0;
    RAKSHA_CAT(",\"lat\":"); if (raksha_num(buf, cap, &n, lat, 6, 1) < 0) return 0;
    RAKSHA_CAT(",\"lng\":"); if (raksha_num(buf, cap, &n, lng, 6, 1) < 0) return 0;
    RAKSHA_CAT(",\"event_type\":"); RAKSHA_STR(event_type);
    RAKSHA_CAT(",\"raw_source\":"); RAKSHA_STR(raw_source);
    if (observed_at && observed_at[0]) {
        RAKSHA_CAT(",\"observed_at\":"); RAKSHA_STR(observed_at);
    } else {
        RAKSHA_CAT(",\"clock_unsynced\":true");
    }
    RAKSHA_CAT(",\"meta\":{\"method\":"); RAKSHA_STR(method);
    RAKSHA_CAT(",\"calibration_ref\":"); RAKSHA_STR(calibration_ref);
    RAKSHA_CAT(",\"vehicle_id\":"); RAKSHA_STR(vehicle_id);
    RAKSHA_CAT(",\"source\":\"in-vehicle-sdk\"");
    if (trip_id && trip_id[0]) { RAKSHA_CAT(",\"trip_id\":"); RAKSHA_STR(trip_id); }
    if (!isnan(accel_g)) { RAKSHA_CAT(",\"accel_g\":"); if (raksha_num(buf, cap, &n, accel_g, 3, 0) < 0) return 0; }
    RAKSHA_CAT("}}");
    return n;
}

#undef RAKSHA_CAT
#undef RAKSHA_STR

#define RAKSHA_FIRMWARE_VERSION "vehicle-sdk/1.0.0"

#endif /* RAKSHA_VEHICLE_PROTOCOL_H */
