"""
RiskCast AI — deterministic, explainable road-risk engine.

Design rules (see docs/architecture.md):
  * Weights and thresholds are configurable — never buried in UI code.
  * Every score is accompanied by the factor list that produced it.
  * The advisory speed NEVER exceeds the legal speed limit.
  * Recommendations are advisory decision support, not official limits.
  * A future validated ML model can be plugged in behind `ModelProvider`
    without changing call sites. This baseline is NOT a trained crash predictor.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from math import radians, sin, cos, sqrt, atan2

# ---------------------------------------------------------------- weights (v1.0)
WEIGHTS = {
    "speeding_severe": 30,   # >= 30 km/h over limit
    "speeding_high": 20,     # >= 20 km/h over limit
    "speeding_moderate": 10, # >= 10 km/h over limit
    "over_limit_any": 5,     # any amount over limit
    "curvature_sharp": 15,
    "curvature_moderate": 8,
    "visibility_poor": 20,   # < 200 m
    "visibility_reduced": 10,# < 500 m
    "rain_heavy": 15,        # >= 7.5 mm/h
    "rain_moderate": 8,      # >= 2.5 mm/h
    "rain_light": 4,         # > 0 mm/h
    "surface_waterlogged": 15,
    "surface_wet": 8,
    "surface_icy": 20,
    "traffic_heavy": 10,
    "traffic_moderate": 5,
    "closing_speed_high": 10,   # relative closing > 60 km/h
    "closing_speed_moderate": 5,# relative closing > 30 km/h
    "obstacle_close": 15,    # obstacle < 50 m
    "obstacle_near": 8,      # obstacle < 150 m
    "sudden_braking": 12,
    "near_miss_history": 10, # >= 5 near-misses in 30 days on segment
    "near_miss_some": 5,     # >= 2 near-misses in 30 days
    "unlit_night": 6,
    "gradient_steep": 5,
}
WEIGHT_VERSION = "riskcast-baseline-1.0"

CURVATURE_SAFE_FRAC = {"none": 1.0, "gentle": 0.95, "moderate": 0.75, "sharp": 0.55}
SURFACE_SAFE_FRAC = {"dry": 1.0, "wet": 0.85, "waterlogged": 0.6, "icy": 0.6}


@dataclass
class RiskInput:
    speed_kmh: float | None = None
    speed_limit_kmh: int = 80
    curvature: str = "gentle"             # none|gentle|moderate|sharp
    visibility_m: float = 1000
    rainfall_mmph: float = 0
    surface: str = "dry"                  # dry|wet|waterlogged|icy
    traffic_density: str = "low"          # low|moderate|heavy
    closing_speed_kmh: float | None = None
    obstacle_distance_m: float | None = None
    sudden_braking: bool = False
    near_misses_30d: int = 0
    lit: bool = True
    is_night: bool = False
    gradient_percent: float = 0.0
    confidence: float = 0.7
    data_source: str = "simulated"        # real|simulated|uploaded|estimated


@dataclass
class RiskFactor:
    code: str
    label: str
    points: int

    def as_dict(self):
        return {"code": self.code, "label": self.label, "points": self.points}


@dataclass
class RiskResult:
    risk_score: int
    category: str
    factors: list[RiskFactor] = field(default_factory=list)
    advisory_speed_kmh: int = 0
    confidence: float = 0.7
    data_source: str = "simulated"
    weight_version: str = WEIGHT_VERSION
    explanation: str = ""


def _env_visibility_factor(visibility_m: float) -> float:
    """Advisory-speed multiplier from visibility."""
    if visibility_m < 100:
        return 0.4
    if visibility_m < 200:
        return 0.6
    if visibility_m < 500:
        return 0.8
    return 1.0


def _env_rain_factor(rainfall_mmph: float) -> float:
    if rainfall_mmph >= 7.5:
        return 0.7
    if rainfall_mmph >= 2.5:
        return 0.85
    if rainfall_mmph > 0:
        return 0.95
    return 1.0


def advisory_speed(inp: RiskInput) -> int:
    """Safe advisory speed = limit * min(geometry, surface, visibility, rain factors).
    Never exceeds the configured legal limit."""
    frac = min(
        CURVATURE_SAFE_FRAC.get(inp.curvature, 0.8),
        SURFACE_SAFE_FRAC.get(inp.surface, 0.85),
        _env_visibility_factor(inp.visibility_m),
        _env_rain_factor(inp.rainfall_mmph),
    )
    if inp.sudden_braking:
        frac = min(frac, 0.6)
    return max(10, int(inp.speed_limit_kmh * frac))


def evaluate_risk(inp: RiskInput, thresholds: tuple[int, int, int] = (26, 51, 76)) -> RiskResult:
    factors: list[RiskFactor] = []

    if inp.speed_kmh is not None and inp.speed_limit_kmh > 0:
        over = inp.speed_kmh - inp.speed_limit_kmh
        if over >= 30:
            factors.append(RiskFactor("speeding_severe", f"Speed {inp.speed_kmh:.0f} km/h exceeds limit by {over:.0f} km/h", WEIGHTS["speeding_severe"]))
        elif over >= 20:
            factors.append(RiskFactor("speeding_high", f"Speed {inp.speed_kmh:.0f} km/h exceeds limit by {over:.0f} km/h", WEIGHTS["speeding_high"]))
        elif over >= 10:
            factors.append(RiskFactor("speeding_moderate", f"Speed {inp.speed_kmh:.0f} km/h exceeds limit by {over:.0f} km/h", WEIGHTS["speeding_moderate"]))
        elif over > 0:
            factors.append(RiskFactor("over_limit_any", f"Speed {inp.speed_kmh:.0f} km/h marginally exceeds limit ({inp.speed_limit_kmh} km/h)", WEIGHTS["over_limit_any"]))

    if inp.curvature == "sharp":
        factors.append(RiskFactor("curvature_sharp", "Sharp curve on this segment", WEIGHTS["curvature_sharp"]))
    elif inp.curvature == "moderate":
        factors.append(RiskFactor("curvature_moderate", "Moderate curve on this segment", WEIGHTS["curvature_moderate"]))

    if inp.visibility_m < 200:
        factors.append(RiskFactor("visibility_poor", f"Poor visibility ({inp.visibility_m:.0f} m)", WEIGHTS["visibility_poor"]))
    elif inp.visibility_m < 500:
        factors.append(RiskFactor("visibility_reduced", f"Reduced visibility ({inp.visibility_m:.0f} m)", WEIGHTS["visibility_reduced"]))

    if inp.rainfall_mmph >= 7.5:
        factors.append(RiskFactor("rain_heavy", f"Heavy rainfall ({inp.rainfall_mmph:.1f} mm/h)", WEIGHTS["rain_heavy"]))
    elif inp.rainfall_mmph >= 2.5:
        factors.append(RiskFactor("rain_moderate", f"Moderate rainfall ({inp.rainfall_mmph:.1f} mm/h)", WEIGHTS["rain_moderate"]))
    elif inp.rainfall_mmph > 0:
        factors.append(RiskFactor("rain_light", f"Light rainfall ({inp.rainfall_mmph:.1f} mm/h)", WEIGHTS["rain_light"]))

    surface_map = {"waterlogged": ("surface_waterlogged", "Waterlogged road surface"),
                   "wet": ("surface_wet", "Wet road surface"),
                   "icy": ("surface_icy", "Icy/frozen road surface")}
    if inp.surface in surface_map:
        code, label = surface_map[inp.surface]
        factors.append(RiskFactor(code, label, WEIGHTS[code]))

    if inp.traffic_density == "heavy":
        factors.append(RiskFactor("traffic_heavy", "Heavy traffic density", WEIGHTS["traffic_heavy"]))
    elif inp.traffic_density == "moderate":
        factors.append(RiskFactor("traffic_moderate", "Moderate traffic density", WEIGHTS["traffic_moderate"]))

    if inp.closing_speed_kmh is not None:
        if inp.closing_speed_kmh >= 60:
            factors.append(RiskFactor("closing_speed_high", f"High closing speed ({inp.closing_speed_kmh:.0f} km/h)", WEIGHTS["closing_speed_high"]))
        elif inp.closing_speed_kmh >= 30:
            factors.append(RiskFactor("closing_speed_moderate", f"Moderate closing speed ({inp.closing_speed_kmh:.0f} km/h)", WEIGHTS["closing_speed_moderate"]))

    if inp.obstacle_distance_m is not None:
        if inp.obstacle_distance_m < 50:
            factors.append(RiskFactor("obstacle_close", f"Obstacle {inp.obstacle_distance_m:.0f} m ahead", WEIGHTS["obstacle_close"]))
        elif inp.obstacle_distance_m < 150:
            factors.append(RiskFactor("obstacle_near", f"Obstacle {inp.obstacle_distance_m:.0f} m ahead", WEIGHTS["obstacle_near"]))

    if inp.sudden_braking:
        factors.append(RiskFactor("sudden_braking", "Sudden braking detected", WEIGHTS["sudden_braking"]))

    if inp.near_misses_30d >= 5:
        factors.append(RiskFactor("near_miss_history", f"{inp.near_misses_30d} near-miss events in last 30 days on this segment", WEIGHTS["near_miss_history"]))
    elif inp.near_misses_30d >= 2:
        factors.append(RiskFactor("near_miss_some", f"{inp.near_misses_30d} near-miss events in last 30 days on this segment", WEIGHTS["near_miss_some"]))

    if inp.is_night and not inp.lit:
        factors.append(RiskFactor("unlit_night", "Unlit segment at night", WEIGHTS["unlit_night"]))

    if abs(inp.gradient_percent) >= 6:
        factors.append(RiskFactor("gradient_steep", f"Steep gradient ({inp.gradient_percent:.1f}%)", WEIGHTS["gradient_steep"]))

    raw = sum(f.points for f in factors)
    score = int(min(100, max(0, raw)))

    mod, high, crit = thresholds
    if score >= crit:
        category = "critical"
    elif score >= high:
        category = "high"
    elif score >= mod:
        category = "moderate"
    else:
        category = "low"

    top = ", ".join(f.label for f in sorted(factors, key=lambda f: -f.points)[:3]) or "No significant risk factors detected"
    explanation = f"Score {score}/100 ({category}). Main contributors: {top}."

    return RiskResult(
        risk_score=score,
        category=category,
        factors=factors,
        advisory_speed_kmh=advisory_speed(inp),
        confidence=max(0.1, min(1.0, inp.confidence)),
        data_source=inp.data_source,
        explanation=explanation,
    )


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0088
    dlat = radians(lat2 - lat1)
    dlng = radians(lng2 - lng1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    return r * 2 * atan2(sqrt(a), sqrt(1 - a))
