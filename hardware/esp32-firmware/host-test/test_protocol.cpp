// Host-side tests for raksha_protocol.h — compiled with plain g++ (no Arduino).
// Emits JSON payloads to stdout so run.sh can validate them against the
// repository schema with Python. Exit code != 0 on any assertion failure.
#include "../raksha_protocol.h"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <string>

using namespace raksha;
static int failures = 0;
#define CHECK(cond) do { if (!(cond)) { std::fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #cond); failures++; } } while (0)

static bool contains(const char* hay, const char* needle) { return std::strstr(hay, needle) != nullptr; }

int main() {
  char buf[640];

  // 1. Nominal telemetry
  SensorSample s; s.temp_c = 31.24f; s.humidity = 58.0f; s.lux = 84.0f; s.rain_raw = 12.0f; s.radar_gate = true; s.gate_count_5s = 3;
  size_t n = buildTelemetry(buf, sizeof buf, "0123abcd", "gw-wb-001", "wb-nh16-km112-113", "2026-12-18T08:15:04Z", 345678, s);
  CHECK(n > 0 && n == std::strlen(buf));
  CHECK(contains(buf, "\"msg_id\":\"0123abcd\""));
  CHECK(contains(buf, "\"observed_at\":\"2026-12-18T08:15:04Z\""));
  CHECK(contains(buf, "\"temp_c\":31.2"));
  CHECK(contains(buf, "\"rain_raw\":12") && contains(buf, "\"calibrated\":false"));
  CHECK(!contains(buf, "rain_mmph"));              // protocol: never emit mm/h uncalibrated
  CHECK(contains(buf, "\"raw_source\":\"real\""));
  CHECK(contains(buf, "\"gate_count_5s\":3"));
  std::printf("TELEMETRY %s\n", buf);

  // 2. Implausible readings become null, NaN never leaks into JSON
  SensorSample bad; bad.temp_c = 95.0f; bad.humidity = NAN; bad.lux = -5.0f; bad.rain_raw = 9000.0f;
  n = buildTelemetry(buf, sizeof buf, "id2", "gw-wb-001", "site", "", 10, bad);
  CHECK(n > 0);
  CHECK(contains(buf, "\"temp_c\":null") && contains(buf, "\"humidity_pct\":null") && contains(buf, "\"lux\":null"));
  CHECK(!contains(buf, "rain_raw"));
  CHECK(!contains(buf, "nan") && !contains(buf, "inf"));
  CHECK(contains(buf, "\"clock_unsynced\":true") && !contains(buf, "observed_at"));
  std::printf("TELEMETRY %s\n", buf);

  // 3. Strings are escaped (a malicious site id cannot break the JSON)
  n = buildTelemetry(buf, sizeof buf, "id3", "n\"o\\de", "si\nte", "", 1, s);
  CHECK(n > 0 && contains(buf, "\"node_id\":\"n\\\"o\\\\de\"") && contains(buf, "\"site_id\":\"si\\nte\""));
  std::printf("TELEMETRY %s\n", buf);

  // 4. Buffer overflow is reported, never written past the end
  char tiny[64]; std::memset(tiny, 'X', sizeof tiny);
  n = buildTelemetry(tiny, 48, "id4", "gw", "site", "", 1, s);
  CHECK(n == 0);
  CHECK(tiny[47] == 0 && tiny[48] == 'X' && tiny[63] == 'X');

  // 5. Health payload + status rule
  HealthSample h; h.rssi_dbm = -61; h.free_heap_kb = 148; h.failed_publish = 0; h.queued = 0;
  n = buildHealth(buf, sizeof buf, "gw-wb-001", "2026-12-18T08:15:30Z", 345678, h);
  CHECK(n > 0 && contains(buf, "\"status\":\"online\"") && contains(buf, "\"rssi_dbm\":-61"));
  std::printf("HEALTH %s\n", buf);
  h.failed_publish = 6;
  CHECK(std::string(healthStatus(h)) == "degraded");
  h.failed_publish = 0; h.queued = 51;
  CHECK(std::string(healthStatus(h)) == "degraded");
  h.rssi_dbm = 7;  // impossible -> null
  n = buildHealth(buf, sizeof buf, "gw", "", 1, h);
  CHECK(contains(buf, "\"rssi_dbm\":null"));
  std::printf("HEALTH %s\n", buf);

  // 6. Back-off: 1,2,4,8,16,32 s then capped at 60 s
  CHECK(backoffMs(0) == 1000 && backoffMs(1) == 2000 && backoffMs(5) == 32000);
  CHECK(backoffMs(6) == 60000 && backoffMs(100) == 60000);

  // 7. Offline queue: FIFO, drops oldest when full, rejects oversize
  OfflineQueue<3, 16> q;
  CHECK(q.push("a") && q.push("b") && q.push("c"));
  CHECK(q.size() == 3 && q.dropped() == 0);
  CHECK(q.push("d"));                                   // evicts "a"
  CHECK(q.size() == 3 && q.dropped() == 1 && std::string(q.peek()) == "b");
  q.pop(); q.pop();
  CHECK(std::string(q.peek()) == "d");
  CHECK(!q.push("this-is-far-too-long-for-the-slot"));
  CHECK(!q.push(""));
  q.pop(); CHECK(q.empty() && q.peek() == nullptr);

  if (failures) { std::fprintf(stderr, "%d check(s) failed\n", failures); return 1; }
  std::fprintf(stderr, "all protocol checks passed\n");
  return 0;
}
