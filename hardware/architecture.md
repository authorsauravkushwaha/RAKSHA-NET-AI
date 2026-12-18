# Hardware Architecture — reference segment

```
            ┌─────────────────────── SENSOR NODE (ESP32) ───────────────────────┐
            │  Radar (presence/velocity)   DHT22   BH1750   Rain gauge           │
            │        │                     │        │        │                   │
            │        └──────────┬──────────┴────────┴────────┘                   │
            │              ESP32 ADC/GPIO/I²C/UART                               │
            │   validate → timestamp (NTP/GPS) → MQTT publish QoS1, retained=false│
            │   watchdog: reconnect w/ exp. backoff; health beacon every 30 s    │
            └──────────────────────────────┬─────────────────────────────────────┘
                                           │ MQTT (TLS in production) topic rakshanet/<site>/telemetry
            ┌──────────────────────────────▼─────────────────────────────────────┐
            │                 EDGE GATEWAY (Raspberry Pi)                        │
            │  mqtt_subscriber → schema validator → SQLite WAL ring buffer       │
            │  forwarder → HTTPS POST /api/v1/telemetry (labels raw_source=real) │
            │  on link loss: queue persists; on restore: replay FIFO             │
            │  health: publishes heartbeat to rakshanet/<site>/health            │
            └──────────────────────────────┬─────────────────────────────────────┘
                                           │ HTTPS (or VPN)
            ┌──────────────────────────────▼─────────────────────────────────────┐
            │                     RAKSHA-NET AI backend                          │
            │  ingest → risk engine → near-miss memory → dashboards / alerts     │
            └────────────────────────────────────────────────────────────────────┘
```

## Failure modes & mitigations
| Failure | Detection | Mitigation |
|---|---|---|
| Node loses Wi-Fi | MQTT keepalive miss | Exponential backoff; local circular log; resume publishes same payload types |
| Gateway loses WAN | Heartbeat absent at backend | `GW-*` shows `offline` in Sensor Management; queued SQLite rows replay on restore; Scenario 7 simulates this |
| Sensor stuck/garbage reading | Range plausibility check in firmware + gateway validator | Reading rejected, `sensor_health` metric decremented, alert raised after N consecutive failures |
| Clock skew | NTP/GPS drift check vs gateway | Timestamps corrected at gateway; skew reported in heartbeat |
| Power loss | Brownout detector | Graceful flush of buffer; resume on boot; no partial JSON published |

## Data honesty rules
1. `raw_source` is set by the producer: `real` (hardware), `simulated` (demo),
   `uploaded` (batch), `estimated` (CV/doppler-derived without calibration).
2. Uncalibrated radar/CV speed is `estimated`, never `real`.
3. Gateway stamps `received_at`; backend keeps producer `observed_at`. Both are stored.
