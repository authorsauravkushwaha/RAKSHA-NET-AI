/*
 * RAKSHA-NET AI — Sensor Node Firmware (ESP32, Arduino core)
 * --------------------------------------------------------------
 * Thin hardware shell around raksha_protocol.h (payloads, validation, back-off,
 * offline queue). The protocol layer is compiled and unit-tested on the host in CI
 * (host-test/run.sh); this file is the only part that needs a board.
 *
 * - Credentials come from build-time flags or the on-device config portal ONLY.
 *   NEVER hardcode real Wi-Fi/MQTT credentials in this file or in git.
 * - Uncalibrated radar gates are presence/motion hints, not certified speeds.
 * - Status: protocol layer host-tested; this shell is NOT yet flashed to hardware.
 *
 * Build (example):
 *   arduino-cli compile --fqbn esp32:esp32:esp32 \
 *     --build-property "compiler.cpp.extra_flags=-DWIFI_SSID=\"lab\" -DWIFI_PASS=\"local-only\"" \
 *     raksha_node.ino
 * Libraries: PubSubClient, DHT sensor library, BH1750 (see hardware/README.md for licences).
 */
#include <WiFi.h>
#include <PubSubClient.h>
#include <DHT.h>
#include <Wire.h>
#include <BH1750.h>
#include <time.h>
#include "esp_system.h"
#include "esp_task_wdt.h"
#include "raksha_protocol.h"

// ----------------------------- configuration (override at build time) -----------------------------
#ifndef WIFI_SSID
#define WIFI_SSID "REPLACE_ME_LAB_ONLY"     // placeholder — never a real network in git
#endif
#ifndef WIFI_PASS
#define WIFI_PASS "REPLACE_ME_LAB_ONLY"
#endif
#ifndef MQTT_HOST
#define MQTT_HOST "192.168.4.1"             // broker on the isolated lab VLAN / local gateway
#endif
#ifndef MQTT_PORT
#define MQTT_PORT 1883                      // production: 8883 + TLS, see sensor-protocol.md
#endif
#ifndef NODE_ID
#define NODE_ID   "node-01"                 // set per device during provisioning
#endif
#ifndef SITE_ID
#define SITE_ID   "site-01"                 // segment code, e.g. wb-nh16-km112-113
#endif
#define TOPIC_TELEMETRY "rakshanet/" SITE_ID "/" NODE_ID "/telemetry"
#define TOPIC_HEALTH    "rakshanet/" SITE_ID "/" NODE_ID "/health"
#define NTP_SERVER      "pool.ntp.org"

// ----------------------------- pins (verify against YOUR board revision) -----------------------------
constexpr int PIN_RADAR_OUT = 34;   // HB100/RCWL gate output
constexpr int PIN_RAIN_ADC  = 35;   // analog rain sensor
constexpr int PIN_DHT       = 4;
constexpr int PIN_LED       = 25;
constexpr int PIN_BUZZER    = 26;

DHT dht(PIN_DHT, DHT22);
BH1750 lightMeter;
WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);
raksha::OfflineQueue<32, 640> offlineQueue;   // ~20 KB RAM: ~64 s of telemetry at 2 s cadence

unsigned long lastPublish = 0, lastHealth = 0, bootMs = 0, nextMqttAttemptMs = 0;
uint32_t mqttAttempt = 0, watchdogResets = 0, failedPublish = 0;
volatile uint16_t gateEdges = 0;
const unsigned long TELEMETRY_MS = 2000, HEALTH_MS = 30000;

void IRAM_ATTR onRadarEdge() { gateEdges++; }

// ----------------------------- time -----------------------------
// Returns "" until NTP has synced; the protocol layer then emits clock_unsynced=true.
const char* isoNow() {
  static char out[32];
  time_t now = time(nullptr);
  if (now < 1700000000) { out[0] = 0; return out; }   // before 2023 => not synced
  struct tm tm_utc;
  gmtime_r(&now, &tm_utc);
  strftime(out, sizeof out, "%Y-%m-%dT%H:%M:%SZ", &tm_utc);
  return out;
}

void msgId(char* out, size_t cap) {
  snprintf(out, cap, "%08lx%08lx", (unsigned long)esp_random(), (unsigned long)millis());
}

// ----------------------------- connectivity -----------------------------
void connectWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  uint32_t attempt = 0;
  while (WiFi.status() != WL_CONNECTED && attempt < 6) {
    delay(raksha::backoffMs(attempt++));
    esp_task_wdt_reset();
  }
  if (WiFi.status() == WL_CONNECTED) configTime(0, 0, NTP_SERVER);
}

// Non-blocking: one attempt per call, spaced by exponential back-off, so the
// sensor loop keeps queueing telemetry while the broker is unreachable.
void connectMqtt() {
  if (mqtt.connected() || WiFi.status() != WL_CONNECTED) return;
  if (millis() < nextMqttAttemptMs) return;
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setBufferSize(1024);
  char clientId[48];
  snprintf(clientId, sizeof clientId, "raksha-%s-%04x", NODE_ID, (unsigned)(esp_random() & 0xffff));
  if (mqtt.connect(clientId)) {
    mqttAttempt = 0;
    failedPublish = 0;
    digitalWrite(PIN_LED, HIGH);
    return;
  }
  digitalWrite(PIN_LED, LOW);
  nextMqttAttemptMs = millis() + raksha::backoffMs(mqttAttempt++) + (esp_random() % 500);
}

// Publish directly when connected, otherwise park in the offline queue.
void publishOrQueue(const char* topic, const char* payload, size_t n) {
  if (mqtt.connected() && mqtt.publish(topic, (const uint8_t*)payload, n, false)) return;
  failedPublish++;
  if (strcmp(topic, TOPIC_TELEMETRY) == 0) offlineQueue.push(payload);   // health is not replayed
}

void drainQueue() {
  uint8_t budget = 4;                                 // replay at most 4 per loop to stay responsive
  while (mqtt.connected() && !offlineQueue.empty() && budget--) {
    const char* p = offlineQueue.peek();
    if (!mqtt.publish(TOPIC_TELEMETRY, (const uint8_t*)p, strlen(p), false)) break;
    offlineQueue.pop();
  }
}

// ----------------------------- sampling -----------------------------
void publishTelemetry() {
  raksha::SensorSample s;
  s.temp_c     = dht.readTemperature();
  s.humidity   = dht.readHumidity();
  s.lux        = lightMeter.readLightLevel();
  s.rain_raw   = (float)analogRead(PIN_RAIN_ADC);
  s.radar_gate = digitalRead(PIN_RADAR_OUT) == HIGH;
  noInterrupts(); s.gate_count_5s = gateEdges; gateEdges = 0; interrupts();

  char id[24]; msgId(id, sizeof id);
  char buf[640];
  size_t n = raksha::buildTelemetry(buf, sizeof buf, id, NODE_ID, SITE_ID, isoNow(),
                                    (millis() - bootMs) / 1000, s);
  if (n == 0) { Serial.println("ERR: telemetry buffer overflow"); return; }
  publishOrQueue(TOPIC_TELEMETRY, buf, n);
}

void publishHealth() {
  raksha::HealthSample h;
  h.rssi_dbm        = WiFi.RSSI();
  h.free_heap_kb    = ESP.getFreeHeap() / 1024;
  h.failed_publish  = failedPublish;
  h.watchdog_resets = watchdogResets;
  h.queued          = offlineQueue.size();
  char buf[384];
  size_t n = raksha::buildHealth(buf, sizeof buf, NODE_ID, isoNow(), (millis() - bootMs) / 1000, h);
  if (n) publishOrQueue(TOPIC_HEALTH, buf, n);
}

// ----------------------------- lifecycle -----------------------------
void setup() {
  Serial.begin(115200);
  pinMode(PIN_RADAR_OUT, INPUT);
  pinMode(PIN_LED, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  digitalWrite(PIN_BUZZER, LOW);
  attachInterrupt(digitalPinToInterrupt(PIN_RADAR_OUT), onRadarEdge, RISING);
  dht.begin();
  Wire.begin(21, 22);
  if (!lightMeter.begin(BH1750::CONTINUOUS_HIGH_RES_MODE)) {
    Serial.println("WARN: BH1750 not detected — lux will be reported as null");
  }
  if (esp_reset_reason() == ESP_RST_TASK_WDT) watchdogResets++;
  // 10 s task watchdog. arduino-esp32 3.x (ESP-IDF 5) changed the API; both cores compile in CI.
#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
  esp_task_wdt_config_t wdt_cfg = {};
  wdt_cfg.timeout_ms = 10000;
  wdt_cfg.idle_core_mask = 0;
  wdt_cfg.trigger_panic = true;
  esp_task_wdt_reconfigure(&wdt_cfg);        // core already initialised the TWDT
#else
  esp_task_wdt_init(10, true);
#endif
  esp_task_wdt_add(NULL);
  bootMs = millis();
  connectWifi();
  connectMqtt();
  Serial.print("raksha-node boot complete, firmware "); Serial.println(raksha::FIRMWARE_VERSION);
}

void loop() {
  esp_task_wdt_reset();
  connectWifi();
  connectMqtt();
  mqtt.loop();
  drainQueue();
  const unsigned long now = millis();
  if (now - lastPublish >= TELEMETRY_MS) { lastPublish = now; publishTelemetry(); }
  if (now - lastHealth   >= HEALTH_MS)   { lastHealth   = now; publishHealth(); }
}
