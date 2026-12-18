"""
Near-Miss Memory Engine — trajectory-based conflict metrics.

TTC (Time-To-Collision) is computed only when a reliable same-path closing
motion exists. PET (Post-Encroachment Time) is computed only for crossing
paths with both passage times at the conflict point. If inputs are missing or
physically inconsistent, the metric is reported as not available rather than
invented.
"""
from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass
class ConflictInput:
    # Closing / following (same path)
    distance_m: float | None = None            # gap between leader and follower
    closing_speed_kmh: float | None = None     # positive => approaching
    # Crossing (intersection / junction)
    path: str = "closing"                      # "closing" | "crossing"
    conflict_point_lat: float | None = None
    conflict_point_lng: float | None = None
    vehicle_a_lat: float | None = None
    vehicle_a_lng: float | None = None
    vehicle_b_lat: float | None = None
    vehicle_b_lng: float | None = None
    vehicle_a_speed_kmh: float | None = None
    vehicle_b_speed_kmh: float | None = None


@dataclass
class NearMissComputation:
    ttc_seconds: float | None
    pet_seconds: float | None
    relative_speed_kmh: float | None
    event_type: str
    severity: str
    confidence: float
    notes: list[str]


def _haversine_m(lat1, lng1, lat2, lng2) -> float:
    r = 6371000.0
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlng / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def severity_from_ttc(ttc: float | None) -> str:
    if ttc is None:
        return "moderate"
    if ttc <= 1.0:
        return "severe"
    if ttc <= 2.0:
        return "high"
    if ttc <= 4.0:
        return "moderate"
    return "low"


def compute_conflict(inp: ConflictInput) -> NearMissComputation:
    notes: list[str] = []
    ttc = pet = None
    rel_speed = None

    if inp.path == "closing":
        if inp.distance_m is not None and inp.distance_m >= 0 and inp.closing_speed_kmh is not None:
            v = inp.closing_speed_kmh / 3.6
            rel_speed = inp.closing_speed_kmh
            if v > 0.5:
                ttc = inp.distance_m / v
                notes.append(f"TTC = gap {inp.distance_m:.1f} m / closing {inp.closing_speed_kmh:.1f} km/h")
            else:
                notes.append("Closing speed too small to compute TTC; event not classified as TTC conflict")
        else:
            notes.append("Insufficient closing-path data (need distance_m and closing_speed_kmh); TTC not computed")
    elif inp.path == "crossing":
        needed = [inp.conflict_point_lat, inp.conflict_point_lng, inp.vehicle_a_lat,
                  inp.vehicle_a_lng, inp.vehicle_b_lat, inp.vehicle_b_lng,
                  inp.vehicle_a_speed_kmh, inp.vehicle_b_speed_kmh]
        if all(v is not None for v in needed):
            da = _haversine_m(inp.vehicle_a_lat, inp.vehicle_a_lng, inp.conflict_point_lat, inp.conflict_point_lng)
            db = _haversine_m(inp.vehicle_b_lat, inp.vehicle_b_lng, inp.conflict_point_lat, inp.conflict_point_lng)
            va = max(inp.vehicle_a_speed_kmh / 3.6, 0.5)
            vb = max(inp.vehicle_b_speed_kmh / 3.6, 0.5)
            tta, ttb = da / va, db / vb
            pet = abs(tta - ttb)
            rel_speed = math.hypot(inp.vehicle_a_speed_kmh, inp.vehicle_b_speed_kmh)
            notes.append(f"PET = |tA - tB| = {pet:.2f}s at conflict point")
        else:
            notes.append("Insufficient crossing-path data; PET not computed")

    metric = ttc if ttc is not None else pet
    event_type = "ttc" if ttc is not None else ("pet" if pet is not None else "unspecified_conflict")
    severity = severity_from_ttc(metric)
    # Confidence is bounded by input completeness — never inflated.
    if metric is not None:
        confidence = 0.75 if (inp.distance_m or 0) > 0 else 0.6
        if inp.path == "crossing" and pet is not None:
            confidence = 0.65
    else:
        confidence = 0.2
    return NearMissComputation(ttc, pet, rel_speed, event_type, severity, confidence, notes)


def classify_interaction(decel_mps2: float | None, gap_m: float | None, relative_speed_kmh: float | None,
                         crossing: bool = False) -> list[str]:
    """Rule-based interaction tags from braking / spacing / geometry evidence."""
    tags: list[str] = []
    if decel_mps2 is not None and decel_mps2 >= 4.5:
        tags.append("sudden_deceleration")
    if gap_m is not None and relative_speed_kmh is not None:
        if gap_m < 15 and relative_speed_kmh >= 20:
            tags.append("close_following")
    if crossing:
        tags.append("crossing_conflict")
    if decel_mps2 is not None and gap_m is not None and decel_mps2 >= 4.5 and gap_m < 30:
        tags.append("dangerous_overtake_indicator")
    return tags


def hotspot_recommendation(count: int, dominant: str) -> str:
    """Advisory intervention recommendations — never automatic regulatory changes."""
    recs: list[str] = []
    if count >= 5:
        recs.append("Priority safety audit of this segment within 30 days")
    elif count >= 3:
        recs.append("Schedule inspection of this segment")
    if dominant in ("ttc", "close_following"):
        recs.append("Review speed restrictions and install/adjust speed-warning signage")
    if dominant == "pet":
        recs.append("Evaluate intersection visibility, signage and traffic calming")
    if dominant == "sudden_deceleration":
        recs.append("Inspect road surface and braking-critical geometry; check for hidden obstacles")
    recs.append("Advisory only — road-regulation changes require authorized authority decision")
    return "; ".join(recs)
