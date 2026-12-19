// Host-side tests for vehicle_protocol.h (compiled with plain g++). Emits JSON
// payloads (one per line) that vehicle/conformance/check.py validates, proving the
// C reference speaks the same contract as the Python/TypeScript references.
// Exit code != 0 on any assertion failure.
#include "vehicle_protocol.h"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <cmath>
#include <string>

static int failures = 0;
#define CHECK(c) do { if (!(c)) { std::fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #c); failures++; } } while (0)

static bool contains(const char* hay, const char* needle) { return std::strstr(hay, needle) != nullptr; }

int main() {
    char buf[1024];

    // 1. Nominal 'real' payload (OBD/CAN, calibrated)
    size_t n = raksha_build_telemetry(
        buf, sizeof buf, "VEH-C-001", "trip-a1b2", "car", "speeding", "real",
        "2026-12-18T08:15:04Z", 95.4, 90.0, NAN, NAN,
        "obd-can", "CAL-2026-12-001", "veh-anon-77", "trip-a1b2", -0.35);
    CHECK(n > 0 && n == std::strlen(buf));
    CHECK(contains(buf, "\"sensor_code\":\"VEH-C-001\""));
    CHECK(contains(buf, "\"raw_source\":\"real\""));
    CHECK(contains(buf, "\"meta\":{\"method\":\"obd-can\""));
    CHECK(contains(buf, "\"calibration_ref\":\"CAL-2026-12-001\""));
    CHECK(contains(buf, "\"source\":\"in-vehicle-sdk\""));
    CHECK(contains(buf, "\"accel_g\":-0.350"));
    CHECK(contains(buf, "\"speed_kmh\":95.4"));
    CHECK(contains(buf, "\"lat\":null") && contains(buf, "\"lng\":null")); // privacy: omitted
    std::printf("VEHICLE %s\n", buf);

    // 2. Unsynced clock -> clock_unsynced:true, no observed_at
    n = raksha_build_telemetry(
        buf, sizeof buf, "VEH-C-002", "trip-c3", "truck", "vehicle", "estimated",
        "", NAN, NAN, 22.3358, 87.3239, "gps-imu", "CAL-X", "veh-anon-9", "", NAN);
    CHECK(contains(buf, "\"clock_unsynced\":true"));
    CHECK(!contains(buf, "observed_at"));
    CHECK(contains(buf, "\"lat\":22.335800"));
    std::printf("VEHICLE %s\n", buf);

    // 3. Overflow reported (build returns 0), never writes a valid full payload
    char tiny[48];
    std::memset(tiny, 'X', sizeof tiny);
    n = raksha_build_telemetry(
        tiny, 40, "VEH-C-003", "trip-d4", "car", "vehicle", "simulated",
        "2026-12-18T08:15:04Z", NAN, NAN, NAN, NAN,
        "obd-can", "CAL-1", "veh-anon", "", NAN);
    CHECK(n == 0);
    // bytes beyond the truncated write must remain untouched (no write past cap)
    CHECK(tiny[40] == 'X' && tiny[47] == 'X');

    if (failures) { std::fprintf(stderr, "%d check(s) failed\n", failures); return 1; }
    std::fprintf(stderr, "all C protocol checks passed\n");
    return 0;
}
