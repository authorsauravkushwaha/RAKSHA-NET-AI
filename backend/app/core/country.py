"""
Country configuration layer.

RAKSHA-NET is not hardwired to any single country's road rules. Each profile
carries speed limits, units, emergency numbers, mapping and routing providers,
road classifications and facility categories. A deployment chooses a profile
via `COUNTRY_PROFILE` (or a JSON override file via `COUNTRY_CONFIG_PATH`).

Profiles below are DEMONSTRATION defaults for deployment planning only.
Local law and validated regulation data always take precedence.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, replace


@dataclass(frozen=True)
class CountryProfile:
    code: str
    name: str
    units: str = "metric"               # metric | imperial (metric default)
    emergency_number: str = ""          # informational display only — never dialed by software
    road_classifications: tuple[str, ...] = ("national_highway", "state_highway", "district_road", "rural_road")
    default_speed_limits_kmh: dict[str, int] = field(default_factory=dict)
    mapping_provider: str = "OpenStreetMap"
    routing_provider: str = "osrm-compatible"
    languages: tuple[str, ...] = ("en",)
    medical_facility_categories: tuple[str, ...] = ("trauma_centre", "district_hospital", "primary_health_centre", "nursing_home")
    traffic_control_integration: str = "none"


_IN = CountryProfile(
    code="IN",
    name="India",
    emergency_number="112",
    default_speed_limits_kmh={"national_highway": 80, "state_highway": 70, "district_road": 50, "rural_road": 40},
    languages=("en", "hi", "bn", "ta", "te", "mr"),
)
_NP = CountryProfile(
    code="NP",
    name="Nepal",
    emergency_number="100",
    default_speed_limits_kmh={"national_highway": 60, "state_highway": 50, "district_road": 40, "rural_road": 30},
    languages=("en", "ne"),
)
_BD = CountryProfile(
    code="BD",
    name="Bangladesh",
    emergency_number="999",
    default_speed_limits_kmh={"national_highway": 80, "state_highway": 60, "district_road": 50, "rural_road": 40},
    languages=("en", "bn"),
)
_KE = CountryProfile(
    code="KE",
    name="Kenya",
    emergency_number="999",
    default_speed_limits_kmh={"national_highway": 110, "state_highway": 100, "district_road": 80, "rural_road": 60},
    languages=("en", "sw"),
)
_DE = CountryProfile(
    code="DE",
    name="Germany",
    emergency_number="112",
    default_speed_limits_kmh={"national_highway": 130, "state_highway": 100, "district_road": 100, "rural_road": 100},
    languages=("en", "de"),
)
_SE = CountryProfile(
    code="SE",
    name="Southeast Asia (mixed traffic)",
    emergency_number="",
    default_speed_limits_kmh={"national_highway": 90, "state_highway": 80, "district_road": 60, "rural_road": 50},
    languages=("en",),
)
_DEFAULT = CountryProfile(code="GENERIC", name="Generic (configure before deployment)",
                          default_speed_limits_kmh={"national_highway": 80, "state_highway": 70, "district_road": 50, "rural_road": 40})

_PROFILES = {p.code: p for p in (_IN, _NP, _BD, _KE, _DE, _SE, _DEFAULT)}


def get_country_profile(code: str | None, override_path: str | None = None) -> CountryProfile:
    base = _PROFILES.get((code or "GENERIC").upper(), _DEFAULT)
    if override_path:
        try:
            with open(override_path, encoding="utf-8") as fh:
                overrides = json.load(fh)
            allowed = {f for f in CountryProfile.__dataclass_fields__}
            base = replace(base, **{k: v for k, v in overrides.items() if k in allowed})
        except Exception as exc:  # never silently ignore a broken override
            raise RuntimeError(f"Failed to load country config override {override_path}: {exc}") from exc
    return base
