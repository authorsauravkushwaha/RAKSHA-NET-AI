from app.services.risk_engine import (VEHICLE_PROFILES, EnvThresholds, RiskConfig,
                                      RiskInput, advisory_speed, evaluate_risk,
                                      stopping_distance_m)


def test_low_risk_clean_conditions():
    r = evaluate_risk(RiskInput(speed_kmh=60, speed_limit_kmh=80))
    assert r.risk_score == 0
    assert r.category == "low"
    assert r.factors == []
    assert r.advisory_speed_kmh <= 80


def test_advisory_never_exceeds_limit():
    for curvature in ("none", "gentle", "moderate", "sharp"):
        for surface in ("dry", "wet", "waterlogged", "icy"):
            adv = advisory_speed(RiskInput(speed_limit_kmh=80, curvature=curvature, surface=surface))
            assert adv <= 80
            assert adv >= 10


def test_advisory_floor_never_exceeds_a_low_limit():
    """Audit item 24: a 10 km/h floor must not exceed a lower legal limit."""
    for limit in (5, 8, 10, 12):
        adv = advisory_speed(RiskInput(speed_limit_kmh=limit, surface="icy",
                                       curvature="sharp", rainfall_mmph=20, visibility_m=30))
        assert adv <= limit


def test_sharp_curve_rain_exceeds_high():
    r = evaluate_risk(RiskInput(speed_kmh=95, speed_limit_kmh=80, curvature="sharp",
                                rainfall_mmph=8.0, visibility_m=180, surface="wet"))
    assert r.risk_score >= 51
    assert r.category in ("high", "critical")
    codes = {f.code for f in r.factors}
    assert {"speeding_moderate", "curvature_sharp", "rain_heavy", "visibility_poor", "surface_wet"} <= codes


def test_factor_explanation_is_explainable():
    r = evaluate_risk(RiskInput(speed_kmh=120, speed_limit_kmh=80, sudden_braking=True))
    assert "Score" in r.explanation
    total = sum(f.points for f in r.factors)
    assert r.raw_score >= total          # + continuous intensity for extreme inputs
    assert r.risk_score == min(100, round(r.raw_score))


def test_custom_thresholds_change_category():
    inp = RiskInput(speed_kmh=90, speed_limit_kmh=80)
    strict = evaluate_risk(inp, (5, 10, 15))
    assert strict.category in ("moderate", "high", "critical")


def test_score_does_not_saturate_the_underlying_index():
    """Audit item 21: clamping must not erase the difference between extremes."""
    heavy = RiskInput(speed_kmh=130, speed_limit_kmh=60, curvature="sharp",
                      rainfall_mmph=20, visibility_m=50, surface="icy",
                      traffic_density="heavy", closing_speed_kmh=80,
                      obstacle_distance_m=20, sudden_braking=True,
                      near_misses_30d=9, lit=False, is_night=True, gradient_percent=8)
    worse = RiskInput(speed_kmh=200, speed_limit_kmh=60, curvature="sharp",
                      rainfall_mmph=40, visibility_m=20, surface="icy",
                      traffic_density="heavy", closing_speed_kmh=120,
                      obstacle_distance_m=5, sudden_braking=True,
                      near_misses_30d=40, lit=False, is_night=True, gradient_percent=12)
    a, b = evaluate_risk(heavy), evaluate_risk(worse)
    assert a.risk_score == 100 and b.risk_score == 100
    assert b.raw_score > a.raw_score
    assert b.risk_probability >= a.risk_probability
    # probabilities saturate near certainty; the index is what orders extremes
    assert a.continuous_intensity < b.continuous_intensity


def test_probability_is_flagged_uncalibrated_without_a_fitted_file():
    r = evaluate_risk(RiskInput(speed_kmh=100, speed_limit_kmh=80))
    assert 0 < r.risk_probability < 1
    assert r.probability_calibrated is False


def test_confidence_is_derived_not_passed_through():
    simulated = evaluate_risk(RiskInput(speed_kmh=100, speed_limit_kmh=80, data_source="simulated"))
    measured = evaluate_risk(RiskInput(speed_kmh=100, speed_limit_kmh=80, data_source="real",
                                       visibility_m=300, rainfall_mmph=1.0, surface="wet",
                                       traffic_density="moderate", sensor_count=3,
                                       speed_uncertainty_kmh=1.0))
    assert measured.confidence > simulated.confidence
    # A caller-supplied confidence can only lower the derived value
    lowered = evaluate_risk(RiskInput(speed_kmh=100, speed_limit_kmh=80, data_source="real",
                                      confidence=0.2))
    assert lowered.confidence <= 0.2
    assert "formula" in measured.confidence_breakdown


def test_obstacle_is_compared_with_stopping_distance():
    """Audit item 25: a fixed 50 m rule ignores speed and friction."""
    fast = evaluate_risk(RiskInput(speed_kmh=120, speed_limit_kmh=120, surface="wet",
                                   obstacle_distance_m=60))
    slow = evaluate_risk(RiskInput(speed_kmh=30, speed_limit_kmh=60, obstacle_distance_m=60))
    assert any(f.code == "obstacle_close" for f in fast.factors)
    assert not any(f.code.startswith("obstacle") for f in slow.factors)
    assert fast.stopping_distance_m > 60


def test_stopping_distance_responds_to_friction_and_grade():
    dry = stopping_distance_m(80, 1.5, 0.70, 0)
    icy = stopping_distance_m(80, 1.5, 0.35, 0)
    downhill = stopping_distance_m(80, 1.5, 0.70, -8)
    assert icy > dry
    assert downhill > dry


def test_vehicle_class_changes_physics_and_sensitivity():
    car = evaluate_risk(RiskInput(speed_kmh=95, speed_limit_kmh=80, surface="wet",
                                  obstacle_distance_m=70, vehicle_class="car"))
    truck = evaluate_risk(RiskInput(speed_kmh=95, speed_limit_kmh=80, surface="wet",
                                    obstacle_distance_m=70, vehicle_class="truck"))
    assert truck.vehicle_class == "truck"
    assert truck.raw_score > car.raw_score               # heavy vehicle penalised more
    assert truck.advisory_speed_kmh <= car.advisory_speed_kmh
    assert VEHICLE_PROFILES["motorcycle"].friction_coeff < VEHICLE_PROFILES["car"].friction_coeff


def test_environmental_thresholds_are_configurable():
    inp = RiskInput(speed_kmh=70, speed_limit_kmh=80, visibility_m=180, rainfall_mmph=6.0)
    default = evaluate_risk(inp)
    strict_env = RiskConfig(env=EnvThresholds(visibility_poor_m=250, rain_heavy_mmph=5.0))
    strict = evaluate_risk(inp, config=strict_env)
    assert any(f.code == "rain_heavy" for f in strict.factors)
    assert not any(f.code == "rain_heavy" for f in default.factors)


def test_weight_overrides_are_honoured():
    cfg = RiskConfig(weights={"speeding_severe": 50})
    r = evaluate_risk(RiskInput(speed_kmh=120, speed_limit_kmh=80), config=cfg)
    assert any(f.code == "speeding_severe" and f.points == 50 for f in r.factors)
