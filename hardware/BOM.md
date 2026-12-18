# Bill of Materials — RAKSHA-NET AI prototype (single segment)

Prices are **indicative street prices (INR/USD, Q3-2026) for budgeting only**;
actual quotes vary by supplier and must be re-verified before procurement.
Nothing here is endorsed; substitutes are expected.

| # | Item | Spec / role | Qty | Indicative price | Class |
|---|---|---|---|---|---|
| 1 | ESP32 DevKit V1 (or ESP32-WROOM-32E dev board) | Sensor MCU, Wi-Fi/BLE, MQTT client | 1 | ₹450–650 / $6–8 | Prototype |
| 2 | Raspberry Pi 4 (2 GB+) or Pi 3 B+ | Edge gateway: buffering, forwarding | 1 | ₹4,500–6,000 / $55–70 | Prototype |
| 3 | 24 GHz doppler radar module (HB100-class or RCWL-0516-class) | Vehicle presence + relative motion | 1–2 | ₹350–900 / $4–10 | Prototype |
| 4 | DHT22 (AM2302) temp/humidity | Environmental baseline | 1 | ₹150–250 / $2–3 | Prototype |
| 5 | BH1750 light sensor | Lux → night visibility proxy | 1 | ₹120–220 / $1.5–3 | Prototype |
| 6 | Rain sensor module (FC-37 class) or tipping-bucket gauge | Rainfall intensity | 1 | ₹150–500 / $2–6 | Prototype |
| 7 | NEO-6M GPS module | Gateway geo-stamp (optional) | 1 | ₹300–450 / $4–5 | Optional |
| 8 | 5 MP USB/CSI camera (Pi cam v2 or generic UVC) | CV speed/classification | 1 | ₹1,500–3,000 / $18–36 | Optional |
| 9 | 16×2 I²C LCD + LED strip (warning signage prototype) | Roadside warning display | 1 | ₹350–700 / $4–8 | Prototype |
| 10 | Active buzzer (5 V) | Audible warning prototype | 1 | ₹20–40 / <$1 | Prototype |
| 11 | IP65 enclosure, gland fittings, DIN rail, surge protection | Weatherproofing | 1 lot | ₹1,500–3,000 / $18–36 | Prototype |
| 12 | 12 V 10 W solar panel + charge controller + 12 V 7 Ah SLA | Power (grid-offline sites) | 1 lot | ₹3,000–5,000 / $36–60 | Optional |
| 13 | PoE or mains adapter 5 V 3 A | Power (grid sites) | 1 | ₹400–800 / $5–10 | Prototype |
| 14 | Industrial radar (TI IWR6843 AOP) + evaluation board | Validated speed measurement class | 1 | ₹28,000–45,000 / $340–540 | Future integration |
| 15 | 4K telephoto IP camera (ANPR-capable) | Enforcement-grade vision | 1 | ₹15,000–40,000 / $180–480 | Future integration |

**Indicative prototype total (items 1–11, 13): ₹9,000–15,000 / $110–175**, excluding mounting civil works.

Notes:
- Radar choice (#3 vs #14) determines whether speed figures are *estimates* (doppler modules) or *calibratable measurements* (TI IWR6843 with proper mounting/calibration). Until calibrated, ALL speed values must be labelled `estimated`.
- Item #12 is needed only where grid power is unavailable; most Indian highway segments have NHAI/state board power or telecom poles available under agreements.
