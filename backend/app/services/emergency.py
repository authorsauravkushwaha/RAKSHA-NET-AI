"""
LifeBridge AI — emergency response recommendation.

Hospital selection is NOT 'nearest wins'. Suitability = weighted combination of:
  * estimated travel time (routing provider),
  * trauma capability level,
  * confirmed ED availability,
  * accessibility (route computed, i.e. not blocked),
  * required capabilities when specified (e.g. CT scan, ventilator).
Dispatchers/clinicians may override the recommendation — overrides are audited.
This is decision support only; no medical triage decisions are automated.
"""
from __future__ import annotations

from dataclasses import dataclass, field

TRAUMA_SCORE = {"I": 1.0, "II": 0.75, "III": 0.45, "none": 0.0}
WEIGHTS = {"time": 0.40, "trauma": 0.30, "availability": 0.20, "capabilities": 0.10}


@dataclass
class HospitalCandidate:
    id: str
    name: str
    lat: float
    lng: float
    ed_available: bool
    trauma_capability: str
    capabilities: list[str] = field(default_factory=list)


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


def score_hospitals(candidates: list[HospitalCandidate], route_fn,
                    origin_lat: float, origin_lng: float,
                    required_capabilities: list[str] | None = None,
                    max_eta_minutes: float = 120.0) -> list[HospitalScore]:
    required = [c.lower() for c in (required_capabilities or [])]
    results: list[HospitalScore] = []
    max_eta_seen = 1.0
    raw: list[tuple[HospitalCandidate, dict]] = []

    for h in candidates:
        route = route_fn(origin_lat, origin_lng, h.lat, h.lng)
        raw.append((h, route))
        max_eta_seen = max(max_eta_seen, route["duration_min"])

    for h, route in raw:
        reasons: list[str] = []
        rejections: list[str] = []
        eta = route["duration_min"]

        if not h.ed_available:
            rejections.append("Emergency department not confirmed available")
        if h.trauma_capability == "none":
            rejections.append("No trauma capability")
        missing = [c for c in required if c not in [cap.lower() for cap in h.capabilities]]
        if missing:
            rejections.append(f"Missing required capabilities: {', '.join(missing)}")
        if eta > max_eta_minutes:
            rejections.append(f"ETA {eta:.0f} min exceeds configurable limit of {max_eta_minutes:.0f} min")

        time_score = max(0.0, 1.0 - (eta / max_eta_seen)) if max_eta_seen else 0.0
        trauma_score = TRAUMA_SCORE.get(h.trauma_capability, 0.0)
        avail_score = 1.0 if h.ed_available else 0.0
        cap_score = 1.0 if not required else (len(required) - len(missing)) / len(required)

        if not rejections:
            reasons.append(f"ETA {eta:.1f} min via {route['provider']} ({'live' if route['live'] else 'simulated estimate'})")
            reasons.append(f"Trauma capability level {h.trauma_capability}")
            reasons.append("ED availability confirmed (as reported by facility feed)")
            if required:
                reasons.append("All required capabilities present")

        suitability = (
            WEIGHTS["time"] * time_score
            + WEIGHTS["trauma"] * trauma_score
            + WEIGHTS["availability"] * avail_score
            + WEIGHTS["capabilities"] * cap_score
        )
        results.append(HospitalScore(
            hospital_id=h.id, name=h.name, suitable=not rejections,
            suitability=round(suitability, 3) if not rejections else 0.0,
            eta_minutes=round(eta, 1), distance_km=route["distance_km"],
            routing_provider=route["provider"], route_live=route["live"],
            reasons=reasons, rejections=rejections,
        ))

    results.sort(key=lambda r: (not r.suitable, -r.suitability))
    return results


def select_ambulance(ambulances, incident_lat: float, incident_lng: float, route_fn):
    """Pick nearest available ambulance by route ETA. Returns (ambulance, route) or None."""
    best = None
    best_eta = None
    for amb in ambulances:
        if getattr(amb, "availability", "available") != "available":
            continue
        route = route_fn(amb.lat, amb.lng, incident_lat, incident_lng)
        if best_eta is None or route["duration_min"] < best_eta:
            best, best_eta = (amb, route), route["duration_min"]
    return best
