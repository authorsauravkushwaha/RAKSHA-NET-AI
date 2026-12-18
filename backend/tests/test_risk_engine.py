from app.services.risk_engine import RiskInput, advisory_speed, evaluate_risk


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
    assert r.risk_score == min(100, total)


def test_custom_thresholds_change_category():
    inp = RiskInput(speed_kmh=90, speed_limit_kmh=80)
    # speeding_moderate = 10 points -> with default thresholds 'low', with tight thresholds 'moderate'
    strict = evaluate_risk(inp, (5, 10, 15))
    assert strict.category in ("moderate", "high", "critical")


def test_score_capped_at_100():
    r = evaluate_risk(RiskInput(speed_kmh=130, speed_limit_kmh=60, curvature="sharp",
                                rainfall_mmph=20, visibility_m=50, surface="icy",
                                traffic_density="heavy", closing_speed_kmh=80,
                                obstacle_distance_m=20, sudden_braking=True,
                                near_misses_30d=9, lit=False, is_night=True, gradient_percent=8))
    assert r.risk_score == 100
    assert r.category == "critical"
