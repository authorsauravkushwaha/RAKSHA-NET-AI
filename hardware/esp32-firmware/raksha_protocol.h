/*
 * RAKSHA-NET node protocol — pure C++11, no Arduino / ESP-IDF dependencies.
 *
 * Everything that can be wrong *without* hardware lives here so it can be
 * compiled and unit-tested on a laptop or in CI (see host-test/):
 *   - sensor plausibility validation
 *   - telemetry / health payload construction (hardware/sensor-protocol.md)
 *   - exponential reconnect back-off
 *   - bounded offline queue (store-and-forward while the broker is unreachable)
 *
 * The .ino is a thin shell around this header: it reads pins, fills a
 * SensorSample, and hands the serialized buffer to PubSubClient.
 *
 * Status: compiled + tested on host (x86-64 g++). NOT yet flashed to an ESP32.
 */
#ifndef RAKSHA_PROTOCOL_H
#define RAKSHA_PROTOCOL_H

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>

namespace raksha {

static const char* FIRMWARE_VERSION = "raksha-node/1.1.0";

// ----------------------------------------------------------------- validation
inline bool plausibleTemp(float t)      { return !std::isnan(t) && t > -20.0f && t < 60.0f; }
inline bool plausibleHumidity(float h)  { return !std::isnan(h) && h >= 0.0f && h <= 100.0f; }
inline bool plausibleRainRaw(float r)   { return !std::isnan(r) && r >= 0.0f && r <= 4095.0f; }
inline bool plausibleLux(float l)       { return !std::isnan(l) && l >= 0.0f && l <= 200000.0f; }
inline bool plausibleRssi(int dbm)      { return dbm <= 0 && dbm >= -120; }

// ----------------------------------------------------------------- samples
struct SensorSample {
  float temp_c      = NAN;
  float humidity    = NAN;
  float lux         = NAN;
  float rain_raw    = NAN;   // ADC counts; never converted to mm/h without a calibrated gauge
  bool  radar_gate  = false; // single-gate presence/motion sensor
  uint16_t gate_count_5s = 0;
};

struct HealthSample {
  int      rssi_dbm        = -127;
  uint32_t free_heap_kb    = 0;
  uint32_t failed_publish  = 0;
  uint32_t watchdog_resets = 0;
  uint32_t queued          = 0;
};

// ----------------------------------------------------------------- tiny JSON writer
// Deliberately minimal: fixed buffer, no allocation, returns false on overflow.
class Json {
 public:
  Json(char* buf, size_t cap) : b_(buf), cap_(cap), n_(0), ok_(cap > 0) { if (ok_) b_[0] = 0; }
  bool ok() const { return ok_; }
  size_t size() const { return n_; }
  void raw(const char* s) { while (*s) put(*s++); }
  void key(const char* k) { comma(); str(k); put(':'); first_ = true; }
  void str(const char* s) {
    put('"');
    for (; *s; ++s) {
      if (*s == '"' || *s == '\\') { put('\\'); put(*s); }
      else if (*s == '\n') { raw("\\n"); }
      else if ((unsigned char)*s < 0x20) { /* drop control chars */ }
      else put(*s);
    }
    put('"');
  }
  void val_str(const char* s) { str(s); first_ = false; }
  void val_bool(bool v) { raw(v ? "true" : "false"); first_ = false; }
  void val_null() { raw("null"); first_ = false; }
  void val_u32(uint32_t v) { char t[16]; std::snprintf(t, sizeof t, "%lu", (unsigned long)v); raw(t); first_ = false; }
  void val_i32(int32_t v)  { char t[16]; std::snprintf(t, sizeof t, "%ld", (long)v); raw(t); first_ = false; }
  void val_f(float v, int decimals = 2) {
    if (std::isnan(v) || std::isinf(v)) { val_null(); return; }
    char t[32]; std::snprintf(t, sizeof t, "%.*f", decimals, (double)v); raw(t); first_ = false;
  }
  void obj_open()  { put('{'); first_ = true; }
  void obj_close() { put('}'); first_ = false; }

 private:
  void comma() { if (!first_) put(','); }
  void put(char c) {
    if (!ok_) return;
    if (n_ + 1 >= cap_) { ok_ = false; b_[cap_ - 1] = 0; return; }
    b_[n_++] = c; b_[n_] = 0;
  }
  char* b_; size_t cap_; size_t n_; bool ok_; bool first_ = true;
};

// ----------------------------------------------------------------- payloads
// observed_at: ISO-8601 UTC string from NTP ("" if clock not yet synced -> field omitted,
// gateway stamps arrival time and marks "clock_unsynced": true).
inline size_t buildTelemetry(char* buf, size_t cap, const char* msg_id, const char* node_id,
                             const char* site_id, const char* observed_at, uint32_t uptime_s,
                             const SensorSample& s) {
  Json j(buf, cap);
  j.obj_open();
  j.key("msg_id");   j.val_str(msg_id);
  j.key("node_id");  j.val_str(node_id);
  j.key("site_id");  j.val_str(site_id);
  if (observed_at && *observed_at) { j.key("observed_at"); j.val_str(observed_at); }
  else { j.key("clock_unsynced"); j.val_bool(true); }
  j.key("uptime_s"); j.val_u32(uptime_s);

  j.key("radar"); j.obj_open();
  j.key("presence"); j.val_bool(s.radar_gate);
  j.key("motion");   j.val_bool(s.radar_gate);     // single-gate sensor: motion == presence
  j.key("gate_count_5s"); j.val_u32(s.gate_count_5s);
  j.obj_close();

  j.key("environment"); j.obj_open();
  j.key("temp_c");       if (plausibleTemp(s.temp_c)) j.val_f(s.temp_c, 1); else j.val_null();
  j.key("humidity_pct"); if (plausibleHumidity(s.humidity)) j.val_f(s.humidity, 0); else j.val_null();
  j.key("lux");          if (plausibleLux(s.lux)) j.val_f(s.lux, 0); else j.val_null();
  if (plausibleRainRaw(s.rain_raw)) {
    j.key("rain_raw"); j.val_f(s.rain_raw, 0);
    j.key("calibrated"); j.val_bool(false);          // protocol rule: raw ADC only, never mm/h
  }
  j.obj_close();

  j.key("raw_source"); j.val_str("real");
  j.key("firmware");   j.val_str(FIRMWARE_VERSION);
  j.obj_close();
  return j.ok() ? j.size() : 0;
}

inline const char* healthStatus(const HealthSample& h) {
  if (h.failed_publish > 5 || h.queued > 50) return "degraded";
  return "online";
}

inline size_t buildHealth(char* buf, size_t cap, const char* node_id, const char* observed_at,
                          uint32_t uptime_s, const HealthSample& h) {
  Json j(buf, cap);
  j.obj_open();
  j.key("node_id"); j.val_str(node_id);
  j.key("status");  j.val_str(healthStatus(h));
  j.key("metrics"); j.obj_open();
  j.key("rssi_dbm");        if (plausibleRssi(h.rssi_dbm)) j.val_i32(h.rssi_dbm); else j.val_null();
  j.key("free_heap_kb");    j.val_u32(h.free_heap_kb);
  j.key("uptime_s");        j.val_u32(uptime_s);
  j.key("failed_publish");  j.val_u32(h.failed_publish);
  j.key("watchdog_resets"); j.val_u32(h.watchdog_resets);
  j.key("queued");          j.val_u32(h.queued);
  j.obj_close();
  if (observed_at && *observed_at) { j.key("observed_at"); j.val_str(observed_at); }
  j.key("firmware"); j.val_str(FIRMWARE_VERSION);
  j.obj_close();
  return j.ok() ? j.size() : 0;
}

// ----------------------------------------------------------------- reconnect back-off
// 1s, 2s, 4s ... capped at 60s; caller adds jitter from a hardware RNG.
inline uint32_t backoffMs(uint32_t attempt) {
  if (attempt == 0) return 1000;
  if (attempt >= 6) return 60000;
  return 1000u << attempt;
}

// ----------------------------------------------------------------- offline queue
// Ring buffer of serialized payloads kept in RAM while the broker is down.
// Oldest messages are dropped first when full (and counted) — the backend is
// idempotent on msg_id so replays after reconnect are safe.
template <size_t N, size_t MSG>
class OfflineQueue {
 public:
  bool push(const char* payload) {
    size_t len = std::strlen(payload);
    if (len == 0 || len >= MSG) return false;
    if (count_ == N) { head_ = (head_ + 1) % N; --count_; ++dropped_; }
    std::memcpy(slot_[(head_ + count_) % N], payload, len + 1);
    ++count_;
    return true;
  }
  const char* peek() const { return count_ ? slot_[head_] : nullptr; }
  void pop() { if (count_) { head_ = (head_ + 1) % N; --count_; } }
  size_t size() const { return count_; }
  uint32_t dropped() const { return dropped_; }
  bool empty() const { return count_ == 0; }

 private:
  char slot_[N][MSG] = {};
  size_t head_ = 0, count_ = 0;
  uint32_t dropped_ = 0;
};

}  // namespace raksha
#endif
