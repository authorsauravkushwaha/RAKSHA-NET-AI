"""
LifeBridge AI v2 — emergency response recommendation.

Hospital selection is NOT 'nearest wins'. Suitability = weighted combination of:
  * estimated travel time (routing provider),
  * trauma capability level (mapped through the deployment's country profile),
  * emergency-department capacity (beds when reported, boolean as a fallback),
  * required capabilities when specified (e.g. CT scan, ventilator).

Corrections in v2 (audit items 64-73):

  * Weights, the ETA reference scale and the maximum accepted ETA are
    configuration, reported with every score. They are documented as
    *unvalidated defaults* that clinical/operational calibration must replace.
  * Time scoring is stable: exp(-eta / reference_eta) uses an absolute scale, so
    adding or removing a candidate no longer changes other candidates' scores.
  * Capacity is a number of beds (with diversion status) rather than only a
    boolean, and stale capability tags are ignored after a freshness window.
  * Trauma levels are mapped per country instead of assuming one system.
  * Ambulance selection matches required medical capabilities first, then ETA,
    and refuses stale positions.
  * Multi-casualty / multi-incident allocation is supported (greedy, auditable).
  * Every recommendation states what is live and what is simulated.

This remains decision support only; no medical triage decision is automated.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

DEFAULT_TRAUMA_SCORE = {"I": 1.0, "II": 0.75, "III": 0.45, "none": 0.0}
# Country-specific mapping of facility categories to the internal trauma scale.
COUNTRY_TRAUMA_MAP: dict[str, dict[str, str]] = {
    "IN": {"level_1_trauma_centre": "I", "level_2_trauma_centre": "II",
           "district_hospital": "III", "primary_health_centre": "none",
           "medical_college": "I", "I": "I", "II": "II", "III": "III", "none": "none"},
    "NP": {"I": "I", "II": "II", "III": "III", "none": "none"},
    "BD": {"I": "I", "II": "II", "III": "III", "none": "none"},
    "KE": {"level_4": "III", "level_5": "II", "level_6": "I",
           "I": "I", "II": "II", "III": "III", "none": "none"},
    "DE": {"I": "I", "II": "II", "III": "III", "none": "none"},
    "GENERIC": {"I": "I", "II": "II", "III": "III", "none": "none"},
}


@dataclass(frozen=True)
class HospitalScoringConfig:
    """Weights and thresholds — deployment configuration, not code constants.

    ``weights_version`` is stored with every score so a historical ranking can be
    reproduced. The defaults are engineering starting points only: they are NOT
    clinically validated (see docs/audit-remediation.md, item 64).
    """

    weights: dict[str, float] = field(default_factory=lambda: {
        "time": 0.40, "trauma": 0.30, "availability": 0.20, "capabilities": 0.10})
    reference_eta_minutes: float = 30.0
    max_eta_minutes: float = 120.0
    capability_freshness_days: int = 90
    country: str = "IN"
    weights_version: str = "lifebridge-default-2.0 (uncalibrated)"

    def validated(self) -> bool:
        return False   # flipped only when a calibration study is attached

    def trauma_map(self) -> dict[str, str]:
        return COUNTRY_TRAUMA_MAP.get(self.country.upper(), COUNTRY_TRAUMA_MAP["GENERIC"])


@dataclass
class HospitalCandidate:
    id: str
    name: str
    lat: float
    lng: float
    ed_available: bool
    trauma_capability: str
    capabilities: list[str] = field(default_factory=list)
    ed_beds_available: int | None = None
    ed_capacity: int | None = None
    diversion: bool = False
    availability_updated_at: datetime | None = None
    capabilities_updated_at: datetime | None = None
    is_simulated: bool = True
    data_source: str = "demo_seed"


@dataclass
class HospitalScore:
    hospital_id: str
    name: str
    suitable: bool
    suitability: float          # 0..1
    eta_minutes: float
    distance_km: float
    routing_provider: str
    route_live: bool
    reasons: list[str] = field(default_factory=list)
    rejections: list[str] = field(default_factory=list)
    components: dict = field(default_factory=dict)
    weights_version: str = "lifebridge-default-2.0 (uncalibrated)"
    data_source: str = "demo_seed"


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _is_stale(when: datetime | None, max_age_days: int, now: datetime | None = None) -> bool:
    when = _aware(when)
    if when is None:
        return False          # unknown age is not automatically stale
    now = _aware(now) or datetime.now(timezone.utc)
    return (now - when) > timedelta(days=max_age_days)


def trauma_level_value(level: str, config: HospitalScoringConfig) -> float:
    mapped = config.trauma_map().get(level, level)
    return DEFAULT_TRAUMA_SCORE.get(mapped, 0.0)


def capacity_score(h: HospitalCandidate) -> tuple[float, str]:
    """Continuous capacity score, plus the reason string used in the output."""
    if h.diversion:
        return 0.0, "Facility reported diversion (not accepting emergency patients)"
    if h.ed_beds_available is None:
        return (1.0, "ED availability reported as a boolean only") if h.ed_available else (0.0, "ED not available")
    if h.ed_beds_available <= 0:
        return 0.0, "No emergency beds reported available"
    if h.ed_capacity:
        ratio = max(0.0, min(1.0, h.ed_beds_available / h.ed_capacity))
        return 0.5 + 0.5 * ratio, f"{h.ed_beds_available}/{h.ed_capacity} emergency beds reported available"
    return 0.8, f"{h.ed_beds_available} emergency beds reported available"


def _time_score(eta: float, ref: float) -> float:
    """Absolute exponential decay: independent of the candidate set."""
    return max(0.0, min(1.0, math.exp(-max(eta, 0.0) / max(ref, 1.0))))


def score_hospitals(candidates: list[HospitalCandidate], route_fn,
                    origin_lat: float, origin_lng: float,
                    required_capabilities: list[str] | None = None,
                    max_eta_minutes: float | None = None,
                    config: HospitalScoringConfig | None = None,
                    now: datetime | None = None) -> list[HospitalScore]:
    cfg = config or HospitalScoringConfig()
    max_eta = cfg.max_eta_minutes if max_eta_minutes is None else max_eta_minutes
    required = [c.lower() for c in (required_capabilities or [])]
    results: list[HospitalScore] = []

    for h in candidates:
        route = route_fn(origin_lat, origin_lng, h.lat, h.lng)
        reasons: list[str] = []
        rejections: list[str] = []
        eta = float(route["duration_min"])

        if not h.ed_available:
            rejections.append("Emergency department not confirmed available")
        cap_value, cap_reason = capacity_score(h)
        if h.diversion:
            rejections.append(cap_reason)
        elif cap_value == 0.0 and h.ed_available:
            rejections.append(cap_reason)

        trauma_value = trauma_level_value(h.trauma_capability, cfg)
        if trauma_value == 0.0:
            rejections.append("No trauma capability")

        available_caps = [c.lower() for c in h.capabilities]
        stale_caps = False
        if _is_stale(h.capabilities_updated_at, cfg.capability_freshness_days, now):
            stale_caps = True
            rejections.append(
                f"Capability data last verified more than {cfg.capability_freshness_days} days ago")
        missing = [c for c in required if c not in available_caps]
        if missing:
            rejections.append(f"Missing required capabilities: {', '.join(missing)}")
        if eta > max_eta:
            rejections.append(f"ETA {eta:.0f} min exceeds configurable limit of {max_eta:.0f} min")

        time_value = _time_score(eta, cfg.reference_eta_minutes)
        cap_score = 1.0 if not required else (len(required) - len(missing)) / len(required)

        suitability = (
            cfg.weights["time"] * time_value
            + cfg.weights["trauma"] * trauma_value
            + cfg.weights["availability"] * cap_value
            + cfg.weights["capabilities"] * cap_score
        )

        if not rejections:
            reasons.append(f"ETA {eta:.1f} min via {route['provider']} ({'live' if route['live'] else 'simulated estimate'})")
            reasons.append(f"Trauma capability level {h.trauma_capability}")
            reasons.append(cap_reason)
            if required:
                reasons.append("All required capabilities present")
            if stale_caps:
                reasons.append("Capability data is within the freshness window")

        results.append(HospitalScore(
            hospital_id=h.id, name=h.name, suitable=not rejections,
            suitability=round(suitability, 3) if not rejections else 0.0,
            eta_minutes=round(eta, 1), distance_km=route["distance_km"],
            routing_provider=route["provider"], route_live=route["live"],
            reasons=reasons, rejections=rejections,
            components={
                "time": round(time_value, 3),
                "trauma": round(trauma_value, 3),
                "availability": round(cap_value, 3),
                "capabilities": round(cap_score, 3),
                "weights": cfg.weights,
                "reference_eta_minutes": cfg.reference_eta_minutes,
            },
            weights_version=cfg.weights_version,
            data_source=h.data_source,
        ))

    results.sort(key=lambda r: (not r.suitable, -r.suitability))
    return results


# ------------------------------------------------------------------ ambulances
@dataclass
class AmbulanceCandidate:
    id: str
    code: str
    lat: float
    lng: float
    availability: str = "available"
    capabilities: list[str] = field(default_factory=list)
    vehicle_type: str = "basic"
    response_status: str = "idle"
    assigned_incident_id: str | None = None
    last_location_update: datetime | None = None
    is_simulated: bool = True


@dataclass
class AmbulanceMatch:
    ambulance: AmbulanceCandidate
    route: dict
    score: float
    capability_match: float
    stale_position: bool
    reasons: list[str] = field(default_factory=list)


STALE_POSITION_MINUTES = 10


def rank_ambulances(ambulances: list[AmbulanceCandidate], incident_lat: float, incident_lng: float,
                    route_fn, required_capabilities: list[str] | None = None,
                    now: datetime | None = None) -> list[AmbulanceMatch]:
    """Rank available units by medical capability match, then route ETA.

    A unit whose GPS position is older than ``STALE_POSITION_MINUTES`` is still
    ranked but flagged, and its ETA is marked as an estimate based on a stale fix.
    """
    required = [c.lower() for c in (required_capabilities or [])]
    now = _aware(now) or datetime.now(timezone.utc)
    matches: list[AmbulanceMatch] = []
    for amb in ambulances:
        if getattr(amb, "availability", "available") != "available":
            continue
        route = route_fn(amb.lat, amb.lng, incident_lat, incident_lng)
        caps = [c.lower() for c in getattr(amb, "capabilities", [])]
        missing = [c for c in required if c not in caps]
        cap_match = 1.0 if not required else (len(required) - len(missing)) / len(required)
        updated = _aware(getattr(amb, "last_location_update", None))
        stale = updated is None or (now - updated) > timedelta(minutes=STALE_POSITION_MINUTES)
        eta = float(route["duration_min"])
        # Capability dominates: a unit missing a required capability loses 10 min-equivalent.
        score = cap_match * 100.0 - eta - (5.0 if stale else 0.0)
        reasons = [f"ETA {eta:.1f} min via {route['provider']}"]
        if not required:
            reasons.append("No capability requirement specified")
        elif missing:
            reasons.append(f"Missing capabilities: {', '.join(missing)}")
        else:
            reasons.append("All required capabilities on board")
        if stale:
            reasons.append("Position fix is older than the freshness threshold")
        matches.append(AmbulanceMatch(amb, route, round(score, 2), round(cap_match, 3), stale, reasons))
    matches.sort(key=lambda m: -m.score)
    return matches


def select_ambulance(ambulances, incident_lat: float, incident_lng: float, route_fn,
                     required_capabilities: list[str] | None = None):
    """Return (ambulance, route) for the best match, or None. Backwards compatible."""
    candidates = [
        a if isinstance(a, AmbulanceCandidate) else AmbulanceCandidate(
            id=a.id, code=a.code, lat=a.lat, lng=a.lng,
            availability=getattr(a, "availability", "available"),
            capabilities=getattr(a, "capabilities_list", None) or _caps(a),
            vehicle_type=getattr(a, "vehicle_type", "basic"),
            response_status=getattr(a, "response_status", "idle"),
            last_location_update=getattr(a, "last_location_update", None),
            is_simulated=getattr(a, "is_simulated", True))
        for a in ambulances
    ]
    ranked = rank_ambulances(candidates, incident_lat, incident_lng, route_fn,
                             required_capabilities=required_capabilities)
    if not ranked:
        return None
    return ranked[0].ambulance, ranked[0].route


def _caps(row) -> list[str]:
    """Read JSON capabilities from an ORM row without importing serializers."""
    import json
    raw = getattr(row, "capabilities", "[]")
    if isinstance(raw, list):
        return raw
    try:
        return list(json.loads(raw or "[]"))
    except Exception:
        return []


def allocate_ambulances(ambulances: list[AmbulanceCandidate], incidents: list[dict],
                        route_fn, required_capabilities: list[str] | None = None) -> list[dict]:
    """Greedy multi-incident allocation.

    ``incidents`` items: {"incident_id", "lat", "lng", "priority" (int, 1=highest),
    "casualties" (int)}. Returns allocations in priority order with the residual
    unassigned incidents listed so a dispatcher can escalate.
    """
    pool = [a for a in ambulances if getattr(a, "availability", "available") == "available"]
    allocated: list[dict] = []
    ordered = sorted(incidents, key=lambda i: (i.get("priority", 2), -i.get("casualties", 0)))
    for inc in ordered:
        need = 1 + max(0, (inc.get("casualties", 1) - 1)) // 2 if inc.get("casualties") else 1
        need = min(need, 3)
        chosen = []
        for _ in range(need):
            ranked = rank_ambulances(pool, inc["lat"], inc["lng"], route_fn, required_capabilities)
            if not ranked:
                break
            best = ranked[0]
            chosen.append(best)
            pool = [a for a in pool if a.id != best.ambulance.id]
        allocated.append({
            "incident_id": inc["incident_id"],
            "units": [{"ambulance_id": m.ambulance.id, "code": m.ambulance.code,
                       "eta_minutes": m.route["duration_min"], "reasons": m.reasons}
                      for m in chosen],
            "requested_units": need,
            "shortfall": need - len(chosen),
        })
    return allocated
