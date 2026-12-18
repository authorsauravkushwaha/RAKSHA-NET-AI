/*
 * RAKSHA-NET AI — Sensor Node Firmware (ESP32, Arduino core)
 * --------------------------------------------------------------
 * Reads configured sensors, validates, timestamps and publishes MQTT telemetry.
 * - Credentials come from build-time flags or the on-device config portal ONLY.
 *   NEVER hardcode real Wi-Fi/MQTT credentials in this file or in git.
 * - Uncalibrated radar gates are presence/motion hints, not certified speeds.
 * - Status: written for reference; NOT flashed/tested on physical hardware.
 *
 * Build (example):
 *   arduino-cli compile --fqbn esp32:esp32:esp32 \
 *     --build-property "compiler.cpp.extra_flags=-DWIFI_SSID=\"lab\" -DWIFI_PASS=\"local-only\"" \
 *     raksha_node.ino
 * DO NOT commit a command line containing real credentials.
 */
#include <WiFi.h>
#include <PubSubClient.h>
#include <DHT.h>
#include <Wire.h>
#include <BH1750.h>
#include <ArduinoJson.h>
#include "esp_task_wdt.h"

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
#define MQTT_PORT 1883
#define NODE_ID   "node-01"                 // set per device during provisioning
#define SITE_ID   "site-01"                 // segment code, e.g. wb-nh16-km112-113
#define TOPIC_TELEMETRY "rakshanet/" SITE_ID "/" NODE_ID "/telemetry"
#define TOPIC_HEALTH    "rakshanet/" SITE_ID "/" NODE_ID "/health"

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

unsigned long lastPublish = 0, lastHealth = 0, bootMs = 0;
uint32_t watchdogResets = 0, failedPublish = 0;
const unsigned long TELEMETRY_MS = 2000, HEALTH_MS = 30000;

// ----------------------------- validation -----------------------------
bool plausibleTemp(float t) { return !isnan(t) && t > -20.0f && t < 60.0f; }
bool plausibleHumidity(float h) { return !isnan(h) && h >= 0.0f && h <= 100.0f; }
bool plausibleRainRaw(float r) { return !isnan(r) && r >= 0.0f && r <= 4095.0f; }

void connectWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  uint8_t backoff = 1;
  while (WiFi.status() != WL_CONNECTED && backoff <= 32) {
    delay(500UL * backoff);
    backoff = backoff < 32 ? backoff * 2 : 32;   // capped exponential backoff
    esp_task_wdt_reset();
  }
}

void connectMqtt() {
  if (mqtt.connected()) return;
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setBufferSize(1024);
  uint8_t attempts = 0;
  while (!mqtt.connected() && attempts < 10) {
    String clientId = String("raksha-") + NODE_ID + "-" + String(random(0xffff), HEX);
    if (mqtt.connect(clientId.c_str())) { failedPublish = 0; return; }
    attempts++;
    delay(1000UL * attempts);                    // linear backoff for broker retries
    esp_task_wdt_reset();
  }
}

void publishTelemetry() {
  float temp = dht.readTemperature();
  float hum  = dht.readHumidity();
  float lux  = lightMeter.readLightLevel();
  float rainRaw = (float)analogRead(PIN_RAIN_ADC);
  int   radarGate = digitalRead(PIN_RADAR_OUT);

  JsonDocument doc;
  doc["msg_id"] = String((uint32_t)esp_random(), HEX);
  doc["node_id"] = NODE_ID;
  doc["site_id"] = SITE_ID;
  doc["uptime_s"] = (millis() - bootMs) / 1000;

  JsonObject radar = doc["radar"].to<JsonObject>();
  radar["presence"] = radarGate == HIGH;
  radar["motion"]   = radarGate == HIGH;   // single-gate sensor: motion == presence; do not over-interpret
  radar["gate_count_5s"] = 0;              // extend with an interrupt counter for real deployments

  JsonObject env = doc["environment"].to<JsonObject>();
  if (plausibleTemp(temp)) env["temp_c"] = temp; else env["temp_c"] = nullptr;
  if (plausibleHumidity(hum)) env["humidity_pct"] = hum; else env["humidity_pct"] = nullptr;
  if (isnan(lux)) { env["lux"] = nullptr; } else { env["lux"] = lux; }
  if (plausibleRainRaw(rainRaw)) { env["rain_raw"] = rainRaw; env["calibrated"] = false; }

  doc["firmware"] = "raksha-node/1.0.0";

  char buf[768];
  size_t n = serializeJson(doc, buf, sizeof(buf));
  if (!mqtt.publish(TOPIC_TELEMETRY, buf, n)) failedPublish++;
}

void publishHealth() {
  JsonDocument doc;
  doc["node_id"] = NODE_ID;
  doc["status"] = failedPublish > 5 ? "degraded" : "online";
  JsonObject m = doc["metrics"].to<JsonObject>();
  m["rssi_dbm"] = WiFi.RSSI();
  m["free_heap_kb"] = ESP.getFreeHeap() / 1024;
  m["uptime_s"] = (millis() - bootMs) / 1000;
  m["failed_publish"] = failedPublish;
  m["watchdog_resets"] = watchdogResets;
  char buf[384];
  size_t n = serializeJson(doc, buf, sizeof(buf));
  mqtt.publish(TOPIC_HEALTH, buf, n);
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_RADAR_OUT, INPUT);
  pinMode(PIN_LED, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  digitalWrite(PIN_BUZZER, LOW);
  dht.begin();
  Wire.begin(21, 22);
  if (!lightMeter.begin(BH1750::CONTINUOUS_HIGH_RES_MODE)) {
    Serial.println("WARN: BH1750 not detected — lux will be reported as null");
  }
  esp_task_wdt_init(10, true);               // 10 s task watchdog
  esp_task_wdt_add(NULL);
  bootMs = millis();
  connectWifi();
  connectMqtt();
  Serial.println("raksha-node boot complete");
}

void loop() {
  esp_task_wdt_reset();
  connectWifi();
  connectMqtt();
  mqtt.loop();
  const unsigned long now = millis();
  if (now - lastPublish >= TELEMETRY_MS) { lastPublish = now; publishTelemetry(); }
  if (now - lastHealth   >= HEALTH_MS)   { lastHealth   = now; publishHealth(); }
}
