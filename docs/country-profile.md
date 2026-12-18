# Country Profile Configuration
**Purpose:** RAKSHA-NET must deploy outside India without a code fork. Runtime profile selection:
`COUNTRY_PROFILE` env var (e.g. `IN`, `NP`, `BD`, `KE`, `DE`, `SE`, `GENERIC`) or a full JSON override via
`COUNTRY_CONFIG_PATH`. Implementation: `backend/app/core/country.py`.

## What a profile carries
| Field | Meaning |
|---|---|
| `emergency_number` | Informational display only. **The platform never dials any number.** |
| `default_speed_limits_kmh` | Per road classification; used to seed segments and sanity-check telemetry |
| `road_classifications` | Segment typing for risk weighting |
| `medical_facility_categories` | Filters for LifeBridge suitability matching |
| `languages` | i18n targets for driver-facing copy |
| `mapping_provider` / `routing_provider` | Defaults shown in UI; OSRM-compatible routing works anywhere |
| `traffic_control_integration` | Future hook for signal/corridor systems; `none` by default |

## Bundled profiles (demonstration defaults)
IN (India, 112) · NP (Nepal, 100) · BD (Bangladesh, 999) · KE (Kenya, 999) · DE (Germany, 112) · SE (mixed SE Asia, empty) · GENERIC.
**These defaults are for planning only.** Local regulation always wins; limits differ by state/province,
vehicle class and signage context. Deployers must review before any advisory is shown publicly.

## Overriding via JSON
```json
{
  "code": "IN-WB",
  "name": "India — West Bengal pilot",
  "emergency_number": "112",
  "default_speed_limits_kmh": {"national_highway": 80, "state_highway": 60, "district_road": 50, "rural_road": 40},
  "medical_facility_categories": ["trauma_centre", "district_hospital", "primary_health_centre"],
  "languages": ["en", "bn"]
}
```
Set `COUNTRY_CONFIG_PATH=/etc/rakshanet/country.json` and restart. Invalid JSON → startup fails loudly.

## Gap analysis before a new country goes live
- [ ] Legal: is automated advisory signage permitted on public roads? Signage design approval?
- [ ] Data: lawful basis for location/telemetry (consent model, DPDP/GDPR/PDPA as applicable)
- [ ] Providers: local ambulance dispatch protocols — this platform recommends, humans call
- [ ] Units: metric assumed everywhere; verify signage units
- [ ] Languages: driver app copy translated and reviewed by native speakers
- [ ] Emergency integration: confirm 112/911-equivalent display rules; never auto-dial
