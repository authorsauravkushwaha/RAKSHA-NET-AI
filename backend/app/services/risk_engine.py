"""
RiskCast AI — deterministic, explainable road-risk engine (v2).

What changed in v2 (audit items 13-27, see docs/audit-remediation.md):
  * The score is no longer saturated: the additive index is preserved in
    ``raw_score`` while ``risk_score`` stays bounded for UI/DB compatibility.
    Two hazards that both clamp to 100 are still ordered by their raw index and
    by the calibrated risk probability.
  * Weights, thresholds and environmental breakpoints are data, not code:
    they can be overridden per deployment (``RiskConfig``) and are reported
    with every assessment so a score is always reproducible.
  * Advisory speed is physics-based: curve-limited speed from lateral friction,
    sight/stopping distance from reaction time + braking + grade, then clamped
    to the legal limit. The 10 km/h floor can never exceed the legal limit.
  * Vehicle-class profiles (motorcycle / car / bus / truck / auto-rickshaw)
    change braking performance, reaction time and factor sensitivity.
  * ``confidence`` is derived from evidence completeness and measurement
    quality instead of being copied from the caller, and ``risk_probability``
    is a documented transform flagged as calibrated=True only when a fitted
    calibration file is present.
  * The operational predictor is still the transparent rule model. A trained
    ML model is NOT silently substituted; see ai-engine/training/MODEL_CARD.md.

Design rules:
  * Weights and thresholds are configurable — never buried in UI code.
  * Every score is accompanied by the factor list that produced it.
  * The advisory speed NEVER exceeds the legal speed limit.
  * Recommendations are advisory decision support, not official limits.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, replace
from math import atan2, cos, exp, radians, sin, sqrt
from pathlib import Path

# ---------------------------------------------------------------- weights (v2.0)
DEFAULT_WEIGHTS: dict[str, float] = {
    "speeding_severe": 30,   # >= 30 km/h over limit
    "speeding_high": 20,     # >= 20 km/h over limit
    "speeding_moderate": 10, # >= 10 km/h over limit
    "over_limit_any": 5,     # any amount over limit
    "curvature_sharp": 15,
    "curvature_moderate": 8,
    "visibility_poor": 20,   # < visibility_poor_m
    "visibility_reduced": 10,
    "rain_heavy": 15,        # >= rain_heavy_mmph
    "rain_moderate": 8,
    "rain_light": 4,
    "surface_waterlogged": 15,
    "surface_wet": 8,
    "surface_icy": 20,
    "traffic_heavy": 10,
    "traffic_moderate": 5,
    "closing_speed_high": 10,   # relative closing > 60 km/h
    "closing_speed_moderate": 5,
    "obstacle_close": 15,    # obstacle closer than stopping distance
    "obstacle_near": 8,
    "sudden_braking": 12,
    "near_miss_history": 10, # >= 5 verified near-misses in 30 days on segment
    "near_miss_some": 5,     # >= 2
    "unlit_night": 6,
    "gradient_steep": 5,
}
# Kept as a module-level alias: existing imports (risk API, ai-engine, tests) use WEIGHTS.
WEIGHTS = DEFAULT_WEIGHTS
WEIGHT_VERSION = "riskcast-baseline-2.0"


# ------------------------------------------------------------------ configuration
@dataclass(frozen=True)
class EnvThresholds:
    """Environmental breakpoints. Local calibration changes these, not the code."""

    visibility_poor_m: float = 200.0
    visibility_reduced_m: float = 500.0
    rain_heavy_mmph: float = 7.5
    rain_moderate_mmph: float = 2.5
    gradient_steep_pct: float = 6.0
    closing_speed_high_kmh: float = 60.0
    closing_speed_moderate_kmh: float = 30.0
    near_miss_many: int = 5
    near_miss_some: int = 2

    def as_dict(self) -> dict:
        return {
            "visibility_poor_m": self.visibility_poor_m,
            "visibility_reduced_m": self.visibility_reduced_m,
            "rain_heavy_mmph": self.rain_heavy_mmph,
            "rain_moderate_mmph": self.rain_moderate_mmph,
            "gradient_steep_pct": self.gradient_steep_pct,
            "closing_speed_high_kmh": self.closing_speed_high_kmh,
            "closing_speed_moderate_kmh": self.closing_speed_moderate_kmh,
            "near_miss_many": self.near_miss_many,
            "near_miss_some": self.near_miss_some,
        }


@dataclass(frozen=True)
class VehicleProfile:
    """Physical + sensitivity profile per vehicle class.

    Braking figures are conservative engineering defaults (dry asphalt, loaded
    vehicle) used for advisory geometry only. They are NOT homologated values
    and must be replaced by measured fleet data before any regulatory use.
    """

    key: str
    label: str
    reaction_time_s: float
    friction_coeff: float          # tyre/road friction used for stopping distance
    max_brake_mps2: float
    speed_tolerance_kmh: float     # enforcement tolerance before "over limit"
    sensitivity: dict[str, float] = field(default_factory=dict)  # weight multipliers


VEHICLE_PROFILES: dict[str, VehicleProfile] = {
    "car": VehicleProfile("car", "Passenger car", 1.5, 0.70, 8.0, 0.0),
    "motorcycle": VehicleProfile(
        "motorcycle", "Motorcycle / two-wheeler", 1.3, 0.55, 7.0, 0.0,
        {"surface_wet": 1.4, "surface_icy": 1.3, "curvature_sharp": 1.3,
         "visibility_poor": 1.15, "unlit_night": 1.4},
    ),
    "truck": VehicleProfile(
        "truck", "Heavy truck", 1.9, 0.60, 5.0, 5.0,
        {"gradient_steep": 1.6, "obstacle_close": 1.4, "obstacle_near": 1.3,
         "speeding_high": 1.2, "speeding_severe": 1.2},
    ),
    "bus": VehicleProfile(
        "bus", "Bus / coach", 1.8, 0.60, 5.5, 3.0,
        {"gradient_steep": 1.4, "obstacle_close": 1.3, "traffic_heavy": 1.2},
    ),
    "auto": VehicleProfile(
        "auto", "Three-wheeler / auto-rickshaw", 1.4, 0.50, 6.0, 0.0,
        {"surface_wet": 1.3, "curvature_sharp": 1.2, "traffic_heavy": 1.2},
    ),
    "unknown": VehicleProfile("unknown", "Unclassified vehicle", 1.5, 0.65, 7.5, 0.0),
}


@dataclass(frozen=True)
class RiskConfig:
    weights: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_WEIGHTS))
    thresholds: tuple[int, int, int] = (26, 51, 76)
    env: EnvThresholds = field(default_factory=EnvThresholds)
    vehicle_class: str = "car"
    version: str = WEIGHT_VERSION

    @property
    def profile(self) -> VehicleProfile:
        return VEHICLE_PROFILES.get(self.vehicle_class, VEHICLE_PROFILES["unknown"])

    def weight(self, code: str) -> float:
        base = float(self.weights.get(code, DEFAULT_WEIGHTS.get(code, 0.0)))
        return base * float(self.profile.sensitivity.get(code, 1.0))


def risk_config_from_settings(thresholds: tuple[int, int, int] | None = None,
                              vehicle_class: str = "car") -> RiskConfig:
    """Build a config from deployment settings (weights JSON, env overrides)."""
    try:
        from app.core.config import get_settings  # local import: keeps module import-light
        s = get_settings()
        weights = dict(DEFAULT_WEIGHTS)
        if getattr(s, "risk_weight_overrides", ""):
            weights.update({k: float(v) for k, v in json.loads(s.risk_weight_overrides).items()})
        env = EnvThresholds(**json.loads(s.risk_env_thresholds)) if getattr(s, "risk_env_thresholds", "") else EnvThresholds()
        thr = thresholds or (s.risk_threshold_moderate, s.risk_threshold_high, s.risk_threshold_critical)
        return RiskConfig(weights=weights, thresholds=thr, env=env, vehicle_class=vehicle_class)
    except Exception:
        return RiskConfig(thresholds=thresholds or (26, 51, 76), vehicle_class=vehicle_class)


# ------------------------------------------------------------------------ inputs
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
    confidence: float | None = None       # optional self-reported quality (0..1)
    data_source: str = "simulated"        # real|simulated|uploaded|estimated
    vehicle_class: str = "car"
    # Optional measurement metadata used to derive confidence
    speed_uncertainty_kmh: float | None = None
    sensor_count: int = 1


@dataclass
class RiskFactor:
    code: str
    label: str
    points: float

    def as_dict(self):
        return {"code": self.code, "label": self.label, "points": round(self.points, 2)}


@dataclass
class RiskResult:
    risk_score: int                       # bounded 0..100 for display / storage
    category: str
    factors: list[RiskFactor] = field(default_factory=list)
    advisory_speed_kmh: int = 0
    confidence: float = 0.7
    data_source: str = "simulated"
    weight_version: str = WEIGHT_VERSION
    explanation: str = ""
    # --- v2 additions ---
    raw_score: float = 0.0                # unbounded additive index (ordering preserved)
    risk_probability: float = 0.0         # monotonic transform of raw_score
    probability_calibrated: bool = False
    vehicle_class: str = "car"
    advisory_speed_basis: dict = field(default_factory=dict)
    stopping_distance_m: float | None = None
    continuous_intensity: float = 0.0
    confidence_breakdown: dict = field(default_factory=dict)
    thresholds: tuple[int, int, int] = (26, 51, 76)


# ------------------------------------------------------------------- physics helpers
CURVATURE_NOMINAL_RADIUS_M = {"none": 2000.0, "gentle": 800.0, "moderate": 300.0, "sharp": 120.0}
SURFACE_ADHESION = {"dry": 1.0, "wet": 0.75, "waterlogged": 0.55, "icy": 0.35}


def stopping_distance_m(speed_kmh: float, reaction_s: float, friction: float,
                        gradient_pct: float = 0.0, brake_decel_mps2: float | None = None) -> float:
    """Reaction distance + braking distance (grade-adjusted).

    v  = speed / 3.6 (m/s)
    d  = v*reaction + v^2 / (2 * max(friction*g + g*grade/100, brake_decel))
    The deceleration actually used is the smaller of the friction-limited and
    the brake-limited value, so a low-friction surface lengthens the distance.
    """
    v = max(speed_kmh, 0.0) / 3.6
    g = 9.80665
    grade = gradient_pct / 100.0
    friction_decel = friction * g + g * grade          # downhill (negative grade) reduces it
    friction_decel = max(friction_decel, 0.5)
    decel = friction_decel if brake_decel_mps2 is None else min(friction_decel, brake_decel_mps2)
    decel = max(decel, 0.5)
    return v * reaction_s + (v * v) / (2.0 * decel)


def curve_safe_speed_kmh(curvature: str, surface: str, gradient_pct: float = 0.0) -> float:
    """Lateral-friction-limited speed for a nominal radius of the curve class.

    v_max = sqrt(127 * R * (e + f))  (AASHTO point-mass form, e=superelevation).
    Superelevation is assumed 0.04; friction is the surface-scaled value.
    """
    radius = CURVATURE_NOMINAL_RADIUS_M.get(curvature, 800.0)
    friction = 0.35 * SURFACE_ADHESION.get(surface, 0.7)
    if gradient_pct < -4:                 # descending: slightly reduced control margin
        friction *= 0.9
    e = 0.04
    return max(15.0, math.sqrt(127.0 * radius * (e + friction)))


# ---------------------------------------------------------------- environmental factors
def _env_visibility_factor(visibility_m: float, env: EnvThresholds = EnvThresholds()) -> float:
    """Advisory-speed multiplier from sight distance (stopping distance limited)."""
    if visibility_m < env.visibility_poor_m / 2:
        return 0.4
    if visibility_m < env.visibility_poor_m:
        return 0.6
    if visibility_m < env.visibility_reduced_m:
        return 0.8
    return 1.0


def _env_rain_factor(rainfall_mmph: float, env: EnvThresholds = EnvThresholds()) -> float:
    if rainfall_mmph >= env.rain_heavy_mmph:
        return 0.7
    if rainfall_mmph >= env.rain_moderate_mmph:
        return 0.85
    if rainfall_mmph > 0:
        return 0.95
    return 1.0


def advisory_speed(inp: RiskInput, config: RiskConfig | None = None) -> int:
    """Physics-based advisory speed.

    The result is the minimum of:
      * the legal limit,
      * the curve-limited speed (lateral friction),
      * the visibility-limited speed (stopping distance must fit in sight distance),
      * rain/surface degradation multipliers,
      * a sudden-braking precaution.
    It is never below 10 km/h *unless the legal limit itself is lower*, because
    an advisory above the legal limit would be unsafe and unlawful.
    """
    cfg = config or RiskConfig()
    limit = max(1, int(inp.speed_limit_kmh))
    profile = cfg.profile

    curve_limit = curve_safe_speed_kmh(inp.curvature, inp.surface, inp.gradient_percent)

    # Largest speed whose stopping distance fits in the available sight distance.
    friction = profile.friction_coeff * SURFACE_ADHESION.get(inp.surface, 0.7)
    sight = max(10.0, inp.visibility_m)
    lo, hi = 1.0, 260.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if stopping_distance_m(mid, profile.reaction_time_s, friction,
                              inp.gradient_percent, profile.max_brake_mps2) <= sight:
            lo = mid
        else:
            hi = mid
    sight_limit = lo

    frac = min(
        _env_visibility_factor(inp.visibility_m, cfg.env),
        _env_rain_factor(inp.rainfall_mmph, cfg.env),
        SURFACE_ADHESION.get(inp.surface, 0.85) ** 0.5,
    )
    candidate = min(limit, curve_limit, sight_limit) * frac
    if inp.sudden_braking:
        candidate = min(candidate, limit * 0.6)

    floor_kmh = min(10.0, float(limit))       # floor can never exceed the legal limit
    result = int(round(max(floor_kmh, min(float(limit), candidate))))
    return int(min(result, limit))


def advisory_speed_basis(inp: RiskInput, config: RiskConfig | None = None) -> dict:
    cfg = config or RiskConfig()
    profile = cfg.profile
    friction = profile.friction_coeff * SURFACE_ADHESION.get(inp.surface, 0.7)
    return {
        "legal_limit_kmh": inp.speed_limit_kmh,
        "curve_limited_kmh": round(curve_safe_speed_kmh(inp.curvature, inp.surface, inp.gradient_percent), 1),
        "visibility_m": inp.visibility_m,
        "stopping_distance_at_advisory_m": round(
            stopping_distance_m(advisory_speed(inp, cfg), profile.reaction_time_s,
                                friction, inp.gradient_percent, profile.max_brake_mps2), 1),
        "reaction_time_s": profile.reaction_time_s,
        "friction_coeff": round(friction, 3),
        "vehicle_class": profile.key,
        "model": "point-mass curve limit + grade-adjusted stopping distance, advisory only",
    }


# ------------------------------------------------------------------- calibration
def _load_calibration() -> dict | None:
    """Optional fitted calibration (isotonic knots) from the training pipeline.

    Calibration is **opt-in**: nothing is loaded unless RISK_CALIBRATION_PATH (or
    the equivalent setting) points at a calibration file. Its metadata is
    surfaced through ``calibration_status()`` so callers can see whether the
    curve was fitted on real field data (``validated_on_real_data``).
    """
    import os

    path = os.environ.get("RISK_CALIBRATION_PATH", "").strip()
    if not path:
        return None
    candidate = Path(path)
    if not candidate.is_file():
        return None
    try:
        return json.loads(candidate.read_text(encoding="utf-8"))
    except Exception:
        return None


_CALIBRATION = _load_calibration()


def calibration_status() -> dict:
    """Whether a fitted calibration file is loaded (drives the API's honest flag)."""
    return {
        "calibrated": _CALIBRATION is not None,
        "validated_on_real_data": bool((_CALIBRATION or {}).get("validated_on_real_data", False)),
        "source": (_CALIBRATION or {}).get("source", "none"),
        "sample_size": (_CALIBRATION or {}).get("sample_size"),
        "note": ("risk_probability uses a fitted calibration curve" if _CALIBRATION
                 else "risk_probability is a monotone heuristic transform, not a calibrated probability"),
    }


def _interp_knots(raw: float, knots: list[list[float]]) -> float:
    if not knots:
        return raw
    xs = [k[0] for k in knots]
    ys = [k[1] for k in knots]
    if raw <= xs[0]:
        return ys[0]
    if raw >= xs[-1]:
        return ys[-1]
    for i in range(1, len(xs)):
        if raw <= xs[i]:
            span = xs[i] - xs[i - 1]
            t = 0.0 if span == 0 else (raw - xs[i - 1]) / span
            return ys[i - 1] + t * (ys[i] - ys[i - 1])
    return ys[-1]


def risk_probability(raw_score: float, config: RiskConfig | None = None) -> tuple[float, bool]:
    """Map the additive index to an incident probability.

    With a fitted calibration file the mapping is the empirical curve.
    Without one, a logistic transform is returned and explicitly flagged as
    NOT calibrated — it preserves ordering but is not a probability claim.
    """
    cfg = config or RiskConfig()
    monotone = 1.0 / (1.0 + exp(-(raw_score - 55.0) / 18.0))
    if _CALIBRATION and _CALIBRATION.get("knots"):
        return min(0.999, max(0.001, _interp_knots(raw_score, _CALIBRATION["knots"]))), True
    return min(0.999, max(0.001, monotone)), False


# --------------------------------------------------------------------- confidence
_SOURCE_RELIABILITY = {"real": 1.0, "uploaded": 0.85, "estimated": 0.6, "simulated": 0.45}


def derive_confidence(inp: RiskInput) -> tuple[float, dict]:
    """Evidence-derived confidence (documented formula, not a pass-through).

    completeness  = share of optional evidence channels that were supplied
    measurement   = 1 - normalised speed uncertainty (if reported)
    source        = provenance reliability weight
    q             = source * (0.55 + 0.45*completeness) * measurement
    Caller-provided ``inp.confidence`` (if any) can only *lower* the result.
    """
    channels = [
        inp.speed_kmh is not None,
        inp.visibility_m < 1000,
        inp.rainfall_mmph > 0,
        inp.surface != "dry",
        inp.traffic_density != "low",
        inp.closing_speed_kmh is not None,
        inp.obstacle_distance_m is not None,
        inp.near_misses_30d > 0,
    ]
    completeness = sum(channels) / len(channels)
    source = _SOURCE_RELIABILITY.get(inp.data_source, 0.5)
    measurement = 1.0
    if inp.speed_uncertainty_kmh is not None and inp.speed_kmh:
        measurement = max(0.5, 1.0 - min(1.0, inp.speed_uncertainty_kmh / max(inp.speed_kmh, 1.0)))
    sensor_factor = min(1.0, 0.9 + 0.05 * max(0, inp.sensor_count - 1))
    q = source * (0.55 + 0.45 * completeness) * measurement * sensor_factor
    if inp.confidence is not None:
        q = min(q, max(0.1, min(1.0, inp.confidence)))
    q = max(0.05, min(1.0, q))
    return round(q, 3), {
        "completeness": round(completeness, 3),
        "source_reliability": source,
        "measurement_quality": round(measurement, 3),
        "sensor_factor": round(sensor_factor, 3),
        "formula": "source * (0.55 + 0.45*completeness) * measurement * sensor_factor",
    }


# ------------------------------------------------------------------ evaluation
def evaluate_risk(inp: RiskInput,
                  thresholds: tuple[int, int, int] | None = None,
                  weights: dict[str, float] | None = None,
                  config: RiskConfig | None = None) -> RiskResult:
    """Evaluate risk and return an explainable, reproducible result."""
    if config is None:
        if thresholds is None and weights is None:
            config = risk_config_from_settings(vehicle_class=inp.vehicle_class)
        else:
            config = RiskConfig(weights=dict(weights or DEFAULT_WEIGHTS),
                                thresholds=thresholds or (26, 51, 76),
                                vehicle_class=inp.vehicle_class)
    elif thresholds is not None or weights is not None:
        config = replace(config, thresholds=thresholds or config.thresholds,
                         weights=dict(weights or config.weights), vehicle_class=inp.vehicle_class)

    env = config.env
    profile = config.profile
    factors: list[RiskFactor] = []
    W = config.weight

    # --- speeding (vehicle-class tolerance applied)
    if inp.speed_kmh is not None and inp.speed_limit_kmh > 0:
        over = inp.speed_kmh - inp.speed_limit_kmh - profile.speed_tolerance_kmh
        label_over = inp.speed_kmh - inp.speed_limit_kmh
        if over >= 30:
            factors.append(RiskFactor("speeding_severe", f"Speed {inp.speed_kmh:.0f} km/h exceeds limit by {label_over:.0f} km/h", W("speeding_severe")))
        elif over >= 20:
            factors.append(RiskFactor("speeding_high", f"Speed {inp.speed_kmh:.0f} km/h exceeds limit by {label_over:.0f} km/h", W("speeding_high")))
        elif over >= 10:
            factors.append(RiskFactor("speeding_moderate", f"Speed {inp.speed_kmh:.0f} km/h exceeds limit by {label_over:.0f} km/h", W("speeding_moderate")))
        elif over > 0:
            factors.append(RiskFactor("over_limit_any", f"Speed {inp.speed_kmh:.0f} km/h marginally exceeds limit ({inp.speed_limit_kmh} km/h)", W("over_limit_any")))

    # --- curvature
    if inp.curvature == "sharp":
        factors.append(RiskFactor("curvature_sharp", "Sharp curve on this segment", W("curvature_sharp")))
    elif inp.curvature == "moderate":
        factors.append(RiskFactor("curvature_moderate", "Moderate curve on this segment", W("curvature_moderate")))

    # --- visibility
    if inp.visibility_m < env.visibility_poor_m:
        factors.append(RiskFactor("visibility_poor", f"Poor visibility ({inp.visibility_m:.0f} m)", W("visibility_poor")))
    elif inp.visibility_m < env.visibility_reduced_m:
        factors.append(RiskFactor("visibility_reduced", f"Reduced visibility ({inp.visibility_m:.0f} m)", W("visibility_reduced")))

    # --- rain
    if inp.rainfall_mmph >= env.rain_heavy_mmph:
        factors.append(RiskFactor("rain_heavy", f"Heavy rainfall ({inp.rainfall_mmph:.1f} mm/h)", W("rain_heavy")))
    elif inp.rainfall_mmph >= env.rain_moderate_mmph:
        factors.append(RiskFactor("rain_moderate", f"Moderate rainfall ({inp.rainfall_mmph:.1f} mm/h)", W("rain_moderate")))
    elif inp.rainfall_mmph > 0:
        factors.append(RiskFactor("rain_light", f"Light rainfall ({inp.rainfall_mmph:.1f} mm/h)", W("rain_light")))

    # --- surface
    surface_map = {"waterlogged": ("surface_waterlogged", "Waterlogged road surface"),
                   "wet": ("surface_wet", "Wet road surface"),
                   "icy": ("surface_icy", "Icy/frozen road surface")}
    if inp.surface in surface_map:
        code, label = surface_map[inp.surface]
        factors.append(RiskFactor(code, label, W(code)))

    # --- traffic
    if inp.traffic_density == "heavy":
        factors.append(RiskFactor("traffic_heavy", "Heavy traffic density", W("traffic_heavy")))
    elif inp.traffic_density == "moderate":
        factors.append(RiskFactor("traffic_moderate", "Moderate traffic density", W("traffic_moderate")))

    # --- closing speed
    if inp.closing_speed_kmh is not None:
        if inp.closing_speed_kmh >= env.closing_speed_high_kmh:
            factors.append(RiskFactor("closing_speed_high", f"High closing speed ({inp.closing_speed_kmh:.0f} km/h)", W("closing_speed_high")))
        elif inp.closing_speed_kmh >= env.closing_speed_moderate_kmh:
            factors.append(RiskFactor("closing_speed_moderate", f"Moderate closing speed ({inp.closing_speed_kmh:.0f} km/h)", W("closing_speed_moderate")))

    # --- obstacle: compared with the physical stopping distance, not a fixed 50 m
    stopping = None
    if inp.obstacle_distance_m is not None:
        ref_speed = inp.speed_kmh if inp.speed_kmh is not None else float(inp.speed_limit_kmh)
        friction = profile.friction_coeff * SURFACE_ADHESION.get(inp.surface, 0.7)
        stopping = stopping_distance_m(ref_speed, profile.reaction_time_s, friction,
                                       inp.gradient_percent, profile.max_brake_mps2)
        if inp.obstacle_distance_m < stopping:
            factors.append(RiskFactor("obstacle_close", f"Obstacle {inp.obstacle_distance_m:.0f} m ahead — inside {stopping:.0f} m stopping distance", W("obstacle_close")))
        elif inp.obstacle_distance_m < stopping * 2:
            factors.append(RiskFactor("obstacle_near", f"Obstacle {inp.obstacle_distance_m:.0f} m ahead — within 2x {stopping:.0f} m stopping distance", W("obstacle_near")))

    # --- braking / history / lighting / gradient
    if inp.sudden_braking:
        factors.append(RiskFactor("sudden_braking", "Sudden braking detected", W("sudden_braking")))

    if inp.near_misses_30d >= env.near_miss_many:
        factors.append(RiskFactor("near_miss_history", f"{inp.near_misses_30d} near-miss events in last 30 days on this segment", W("near_miss_history")))
    elif inp.near_misses_30d >= env.near_miss_some:
        factors.append(RiskFactor("near_miss_some", f"{inp.near_misses_30d} near-miss events in last 30 days on this segment", W("near_miss_some")))

    if inp.is_night and not inp.lit:
        factors.append(RiskFactor("unlit_night", "Unlit segment at night", W("unlit_night")))

    if abs(inp.gradient_percent) >= env.gradient_steep_pct:
        factors.append(RiskFactor("gradient_steep", f"Steep gradient ({inp.gradient_percent:.1f}%)", W("gradient_steep")))

    # Continuous intensity keeps ordering meaningful beyond a fixed band.
    # Two "30 km/h over" events at 65 and 120 km/h over should not score the same.
    intensity = 0.0
    if inp.speed_kmh is not None and inp.speed_limit_kmh > 0:
        over = inp.speed_kmh - inp.speed_limit_kmh - profile.speed_tolerance_kmh
        intensity += max(0.0, over - 30.0) * 0.25          # beyond the severe band
    intensity += max(0.0, inp.rainfall_mmph - env.rain_heavy_mmph) * 0.5
    if inp.closing_speed_kmh is not None:
        intensity += max(0.0, inp.closing_speed_kmh - env.closing_speed_high_kmh) * 0.1
    intensity += max(0, inp.near_misses_30d - env.near_miss_many) * 0.5
    if stopping and inp.obstacle_distance_m is not None and stopping > 0:
        if inp.obstacle_distance_m < stopping:
            intensity += (stopping - inp.obstacle_distance_m) / stopping * 10.0
    intensity = round(intensity, 3)

    raw = round(sum(f.points for f in factors) + intensity, 3)
    score = int(min(100, max(0, round(raw))))

    mod, high, crit = config.thresholds
    if raw >= crit:
        category = "critical"
    elif raw >= high:
        category = "high"
    elif raw >= mod:
        category = "moderate"
    else:
        category = "low"

    probability, calibrated = risk_probability(raw, config)
    confidence, breakdown = derive_confidence(inp)

    top = ", ".join(f.label for f in sorted(factors, key=lambda f: -f.points)[:3]) or "No significant risk factors detected"
    saturation = " (index saturated at 100; raw index preserved)" if raw > 100 else ""
    extra = f" Continuous intensity +{intensity:.1f}." if intensity else ""
    explanation = f"Score {score}/100 ({category}){saturation}. Main contributors: {top}.{extra}"

    basis = advisory_speed_basis(inp, config)
    return RiskResult(
        risk_score=score,
        category=category,
        factors=factors,
        advisory_speed_kmh=advisory_speed(inp, config),
        confidence=confidence,
        data_source=inp.data_source,
        weight_version=config.version,
        explanation=explanation,
        raw_score=raw,
        risk_probability=round(probability, 4),
        probability_calibrated=calibrated,
        vehicle_class=profile.key,
        advisory_speed_basis=basis,
        stopping_distance_m=round(stopping, 1) if stopping is not None else None,
        continuous_intensity=intensity,
        confidence_breakdown=breakdown,
        thresholds=config.thresholds,
    )


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0088
    dlat = radians(lat2 - lat1)
    dlng = radians(lng2 - lng1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    return r * 2 * atan2(sqrt(a), sqrt(1 - a))
