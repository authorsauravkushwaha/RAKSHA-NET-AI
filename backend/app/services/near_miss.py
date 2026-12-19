"""
Near-Miss Memory Engine v2 — trajectory-based conflict metrics.

Corrections to the first implementation (audit items 28-42):

  * PET is measured from *observed passage timestamps* at the conflict point
    (``vehicle_a_clear_at`` -> ``vehicle_b_passage_at``). Distances divided by
    speed are arrival-time estimates, not Post-Encroachment Times, so they are
    returned separately as ``arrival_gap_seconds`` and never labelled PET.
  * TTC and PET use separate severity scales: they measure different physics
    (approach-to-collision vs. encroachment separation).
  * TTC solves the constant-acceleration equation
        d(t) = d0 + v_rel*t + 0.5*a_rel*t^2
    so a closing vehicle that is already braking is not scored as if it kept
    closing at a constant rate.
  * Confidence is propagated from measurement uncertainty (position/speed/time
    sigma) instead of being a hardcoded constant.
  * Overtaking classification uses headings, lane offset and passing geometry,
    not only "braked hard while close".
  * Events carry a deterministic de-duplication fingerprint, hotspots are
    aggregated per ~250 m cell over a rolling window with exposure
    normalisation, and the dominant event type comes from frequency, not the
    newest event.

Nothing here invents a metric: when the required evidence is missing the
metric is ``None`` and a note explains why.
"""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

EARTH_RADIUS_M = 6371000.0


# ------------------------------------------------------------------ severity scales
TTC_SEVERITY: tuple[tuple[float, str], ...] = ((1.0, "severe"), (2.0, "high"), (4.0, "moderate"))
PET_SEVERITY: tuple[tuple[float, str], ...] = ((0.5, "severe"), (1.0, "high"), (2.0, "moderate"))


def severity_from_ttc(ttc: float | None) -> str:
    """TTC severity: <1 s severe, <2 s high, <4 s moderate, else low."""
    if ttc is None:
        return "moderate"
    for limit, label in TTC_SEVERITY:
        if ttc <= limit:
            return label
    return "low"


def severity_from_pet(pet: float | None) -> str:
    """PET severity uses a stricter scale — PET is a direct encroachment gap."""
    if pet is None:
        return "moderate"
    for limit, label in PET_SEVERITY:
        if pet <= limit:
            return label
    return "low"


def severity_for(event_type: str, ttc: float | None, pet: float | None) -> str:
    if event_type == "pet":
        return severity_from_pet(pet)
    if event_type == "ttc":
        return severity_from_ttc(ttc)
    return "low"


# ------------------------------------------------------------------------ inputs
@dataclass
class ConflictInput:
    # --- closing / following (same path) ---
    distance_m: float | None = None              # gap between leader and follower
    closing_speed_kmh: float | None = None       # positive => approaching
    relative_accel_mps2: float | None = None     # +ve => closing faster (accel)
    # --- crossing (junction) ---
    path: str = "closing"                        # "closing" | "crossing"
    conflict_point_lat: float | None = None
    conflict_point_lng: float | None = None
    vehicle_a_lat: float | None = None
    vehicle_a_lng: float | None = None
    vehicle_b_lat: float | None = None
    vehicle_b_lng: float | None = None
    vehicle_a_speed_kmh: float | None = None
    vehicle_b_speed_kmh: float | None = None
    vehicle_a_heading_deg: float | None = None
    vehicle_b_heading_deg: float | None = None
    # Actual observations at the conflict point (required for a real PET)
    vehicle_a_passage_at: datetime | None = None
    vehicle_a_clear_at: datetime | None = None   # time A finished crossing
    vehicle_b_passage_at: datetime | None = None
    vehicle_b_clear_at: datetime | None = None
    # --- measurement quality (1-sigma) ---
    position_sigma_m: float = 3.0
    speed_sigma_kmh: float = 2.0
    time_sigma_s: float = 0.2
    # --- de-duplication identity ---
    road_segment_id: str | None = None
    vehicle_a: str | None = None
    vehicle_b: str | None = None
    device_id: str | None = None


@dataclass
class NearMissComputation:
    ttc_seconds: float | None
    pet_seconds: float | None
    relative_speed_kmh: float | None
    event_type: str
    severity: str
    confidence: float
    notes: list[str]
    arrival_gap_seconds: float | None = None      # estimate, NOT a PET
    confidence_basis: dict = field(default_factory=dict)


def _haversine_m(lat1, lng1, lat2, lng2) -> float:
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlng / 2) ** 2
    return EARTH_RADIUS_M * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _seconds_between(a: datetime | None, b: datetime | None) -> float | None:
    if a is None or b is None:
        return None
    if a.tzinfo is None:
        a = a.replace(tzinfo=timezone.utc)
    if b.tzinfo is None:
        b = b.replace(tzinfo=timezone.utc)
    return (b - a).total_seconds()


def ttc_with_acceleration(distance_m: float, closing_speed_kmh: float,
                          relative_accel_mps2: float = 0.0) -> tuple[float | None, str]:
    """Smallest positive root of d0 + v*t + 0.5*a*t^2 = 0.

    Returns (ttc, note). ``None`` means no future collision under this motion
    model (e.g. already separating and not accelerating into the leader).
    """
    v = closing_speed_kmh / 3.6
    a = relative_accel_mps2
    if abs(a) < 1e-9:
        if v <= 0.5:
            return None, "Closing speed too small to compute TTC"
        return distance_m / v, f"TTC = gap {distance_m:.1f} m / closing {closing_speed_kmh:.1f} km/h"
    disc = v * v + 2 * a * distance_m
    if disc < 0:
        return None, "No collision predicted: deceleration too weak/strong for this gap"
    sqrt_disc = math.sqrt(disc)
    roots = [(-v + sqrt_disc) / a, (-v - sqrt_disc) / a]
    positive = [r for r in roots if r > 0]
    if not positive:
        return None, "No positive TTC root: kinematics indicate separation"
    t = min(positive)
    return t, (f"TTC = {t:.2f} s from gap {distance_m:.1f} m, closing {closing_speed_kmh:.1f} km/h, "
               f"relative accel {a:+.2f} m/s^2")


def _confidence_from_sigma(metric_s: float | None, sigma_s: float, completeness: float) -> tuple[float, dict]:
    """Relative-uncertainty confidence: c = completeness * exp(-sigma/|metric|).

    A 0.25 s sigma on a 1 s TTC yields exp(-0.25)=0.78 relative confidence;
    the same sigma on a 5 s TTC yields 0.95. Floored at 0.05, capped at 0.97.
    """
    if metric_s is None or metric_s <= 0:
        return 0.05, {"reason": "no metric", "completeness": completeness}
    rel = sigma_s / metric_s
    c = completeness * math.exp(-rel)
    c = max(0.05, min(0.97, c))
    return round(c, 3), {"sigma_s": round(sigma_s, 3), "relative_sigma": round(rel, 3),
                         "completeness": round(completeness, 3),
                         "formula": "completeness * exp(-sigma_s / metric_s)"}


def compute_conflict(inp: ConflictInput) -> NearMissComputation:
    notes: list[str] = []
    ttc = pet = None
    rel_speed = None
    arrival_gap = None
    completeness_terms: list[float] = []

    if inp.path == "closing":
        if inp.distance_m is not None and inp.distance_m >= 0 and inp.closing_speed_kmh is not None:
            rel_speed = inp.closing_speed_kmh
            ttc, note = ttc_with_acceleration(inp.distance_m, inp.closing_speed_kmh,
                                              inp.relative_accel_mps2 or 0.0)
            notes.append(note)
            completeness_terms.append(1.0)
            if inp.relative_accel_mps2 is not None:
                completeness_terms.append(0.9)   # motion model has measured acceleration
        else:
            notes.append("Insufficient closing-path data (need distance_m and closing_speed_kmh); TTC not computed")
    elif inp.path == "crossing":
        # --- real PET: requires observed passage/clearance timestamps ---
        if inp.vehicle_a_passage_at and inp.vehicle_b_passage_at:
            a_exit = inp.vehicle_a_clear_at or inp.vehicle_a_passage_at
            b_exit = inp.vehicle_b_clear_at or inp.vehicle_b_passage_at
            if inp.vehicle_a_clear_at and inp.vehicle_b_clear_at:
                # canonical PET: A leaves the conflict area, then B enters it
                t = _seconds_between(inp.vehicle_a_clear_at, inp.vehicle_b_passage_at)
                if t is None or t < 0:
                    t = _seconds_between(inp.vehicle_b_clear_at, inp.vehicle_a_passage_at)
                pet = None if t is None else abs(t)
                notes.append(f"PET = |t_A_clear - t_B_enter| = {pet:.2f}s (observed pass timestamps)"
                             if pet is not None else "Passage ordering inconsistent; PET not computed")
            else:
                pet = abs(_seconds_between(a_exit, b_exit) or 0.0)
                notes.append(f"PET = |tA - tB| = {pet:.2f}s from observed conflict-point passage times")
            completeness_terms.append(1.0)
            if inp.vehicle_a_clear_at and inp.vehicle_b_clear_at:
                completeness_terms.append(1.0)
        else:
            notes.append("PET requires observed conflict-point passage timestamps "
                         "(vehicle_a_passage_at / vehicle_b_passage_at); not computed")

        # --- arrival-time gap is kept, clearly labelled as an estimate ---
        needed = [inp.conflict_point_lat, inp.conflict_point_lng, inp.vehicle_a_lat,
                  inp.vehicle_a_lng, inp.vehicle_b_lat, inp.vehicle_b_lng,
                  inp.vehicle_a_speed_kmh, inp.vehicle_b_speed_kmh]
        if all(v is not None for v in needed):
            da = _haversine_m(inp.vehicle_a_lat, inp.vehicle_a_lng, inp.conflict_point_lat, inp.conflict_point_lng)
            db = _haversine_m(inp.vehicle_b_lat, inp.vehicle_b_lng, inp.conflict_point_lat, inp.conflict_point_lng)
            va = max(inp.vehicle_a_speed_kmh / 3.6, 0.5)
            vb = max(inp.vehicle_b_speed_kmh / 3.6, 0.5)
            arrival_gap = abs(da / va - db / vb)
            rel_speed = math.hypot(inp.vehicle_a_speed_kmh, inp.vehicle_b_speed_kmh)
            notes.append(f"Arrival-time gap (straight-line estimate) = {arrival_gap:.2f}s — "
                         "diagnostic only, NOT a Post-Encroachment Time")
        else:
            notes.append("Crossing geometry incomplete; arrival-time gap not computed")

    if ttc is not None:
        event_type = "ttc"
        metric = ttc
        sigma = (inp.position_sigma_m / max(inp.closing_speed_kmh / 3.6, 0.5)
                 + metric * (inp.speed_sigma_kmh / max(inp.closing_speed_kmh, 1.0)))
    elif pet is not None:
        event_type = "pet"
        metric = pet
        sigma = inp.time_sigma_s * math.sqrt(2.0)
    else:
        event_type = "unspecified_conflict"
        metric = None
        sigma = 0.0

    completeness = (sum(completeness_terms) / 2.0) if completeness_terms else 0.0
    confidence, basis = _confidence_from_sigma(metric, sigma, max(completeness, 0.0))
    severity = severity_for(event_type, ttc, pet)

    return NearMissComputation(ttc, pet, rel_speed, event_type, severity, confidence, notes,
                               arrival_gap_seconds=arrival_gap, confidence_basis=basis)


# ------------------------------------------------------------------ interactions
def heading_difference_deg(a: float | None, b: float | None) -> float | None:
    if a is None or b is None:
        return None
    d = abs((a - b) % 360.0)
    return 360.0 - d if d > 180.0 else d


def classify_interaction(decel_mps2: float | None, gap_m: float | None,
                         relative_speed_kmh: float | None, crossing: bool = False,
                         heading_diff_deg: float | None = None,
                         lateral_offset_m: float | None = None,
                         lane_count: int | None = None,
                         same_direction: bool | None = None) -> list[str]:
    """Rule-based interaction tags from braking, spacing and *geometry* evidence.

    ``heading_diff_deg`` and ``lateral_offset_m`` are what separate a normal
    pass from a dangerous overtake; without them the engine will not emit
    ``dangerous_overtake``.
    """
    tags: list[str] = []
    if decel_mps2 is not None and decel_mps2 >= 4.5:
        tags.append("sudden_deceleration")
    if gap_m is not None and relative_speed_kmh is not None and gap_m < 15 and relative_speed_kmh >= 20:
        tags.append("close_following")
    if crossing:
        tags.append("crossing_conflict")

    if heading_diff_deg is not None and heading_diff_deg >= 120:
        tags.append("head_on_risk")
    if heading_diff_deg is not None and same_direction is None:
        same_direction = heading_diff_deg < 45

    overtake_evidence = (gap_m is not None and lateral_offset_m is not None
                         and heading_diff_deg is not None)
    if overtake_evidence:
        tight = lateral_offset_m < 1.0
        fast = relative_speed_kmh is not None and relative_speed_kmh >= 15
        braked = decel_mps2 is not None and decel_mps2 >= 4.0
        crowded = lane_count is not None and lane_count <= 2
        if same_direction and tight and (fast or braked or crowded):
            tags.append("dangerous_overtake")
            tags.append("close_pass")
    elif decel_mps2 is not None and gap_m is not None and decel_mps2 >= 4.5 and gap_m < 30:
        # Evidence is insufficient for an overtake call: record the observation,
        # not an inferred manoeuvre.
        tags.append("close_pass_unclassified")
    return tags


def dedup_fingerprint(*, road_segment_id: str | None, event_type: str,
                      vehicle_a: str | None, vehicle_b: str | None,
                      occurred_at: datetime | None, device_id: str | None = None,
                      bucket_seconds: int = 30) -> str:
    """Stable fingerprint so the same physical conflict cannot be counted twice."""
    when = occurred_at or datetime.now(timezone.utc)
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    bucket = int(when.timestamp()) // max(1, bucket_seconds)
    vehicles = "|".join(sorted(v for v in (vehicle_a, vehicle_b) if v))
    raw = f"{road_segment_id or '-'}:{event_type}:{vehicles}:{device_id or '-'}:{bucket}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


# ---------------------------------------------------------------------- hotspots
def cell_key(lat: float, lng: float, cell_m: float = 250.0) -> str:
    """Rounded spatial cell (~250 m) so long segments cannot hide sub-hotspots."""
    dlat = cell_m / 111_320.0
    dlng = cell_m / (111_320.0 * max(0.15, math.cos(math.radians(lat))))
    return f"{round(lat / dlat)}:{round(lng / dlng)}"


def decay_weight(occurred_at: datetime | None, now: datetime | None = None,
                 half_life_days: float = 30.0) -> float:
    """Exponential time-decay so stale events stop driving the hotspot."""
    if occurred_at is None:
        return 0.5
    if now is None:
        now = datetime.now(timezone.utc)
    if occurred_at.tzinfo is None:
        occurred_at = occurred_at.replace(tzinfo=timezone.utc)
    age_days = max(0.0, (now - occurred_at).total_seconds() / 86400.0)
    return 0.5 ** (age_days / max(half_life_days, 1e-6))


def aggregate_hotspot(events: list[dict], exposure_passes: int = 0,
                      now: datetime | None = None, half_life_days: float = 30.0,
                      window_days: int = 30) -> dict:
    """Aggregate near-miss records into an exposure-normalised hotspot summary.

    Each event is a dict with at least ``event_type``, ``severity`` and
    ``occurred_at`` (ISO string or datetime) and ``verification_status``.
    Unverified events are counted separately and never drive severity.
    """
    now = now or datetime.now(timezone.utc)
    counts: dict[str, int] = {}
    weighted = 0.0
    severe = 0
    verified = 0
    for ev in events:
        when = ev.get("occurred_at")
        if isinstance(when, str):
            try:
                when = datetime.fromisoformat(when.replace("Z", "+00:00"))
            except ValueError:
                when = None
        if when is not None and (now - (when if when.tzinfo else when.replace(tzinfo=timezone.utc))
                                 ) > timedelta(days=window_days):
            continue
        status = ev.get("verification_status", "unverified")
        if status == "rejected":
            continue
        etype = ev.get("event_type") or "unspecified_conflict"
        if status == "verified":
            counts[etype] = counts.get(etype, 0) + 1
            verified += 1
            weighted += decay_weight(when, now, half_life_days) * (
                {"low": 1, "moderate": 2, "high": 3, "severe": 4}.get(ev.get("severity", "moderate"), 2))
            if ev.get("severity") in ("high", "severe"):
                severe += 1
    dominant = max(counts, key=counts.get) if counts else ""
    unverified = sum(1 for ev in events
                     if ev.get("verification_status", "unverified") == "unverified")
    total = sum(counts.values()) + unverified
    rate = (verified / exposure_passes * 1000.0) if exposure_passes else None
    return {
        "window_days": window_days,
        "total_events": total,
        "verified_events": verified,
        "unverified_events": unverified,
        "severe_events": severe,
        "decayed_weight": round(weighted, 2),
        "dominant_event_type": dominant,
        "event_type_counts": counts,
        "exposure_passes": exposure_passes,
        "verified_rate_per_1000_passes": round(rate, 3) if rate is not None else None,
        "exposure_note": ("Exposure-normalised rate available" if exposure_passes
                          else "No traffic exposure recorded — count is NOT a rate"),
    }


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
    if dominant == "dangerous_overtake":
        recs.append("Review overtaking prohibitions, centre-line marking and enforcement")
    recs.append("Advisory only — road-regulation changes require authorized authority decision")
    return "; ".join(recs)
