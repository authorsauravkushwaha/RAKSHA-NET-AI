from app.services.near_miss import (ConflictInput, classify_interaction,
                                     compute_conflict, hotspot_recommendation)


def test_ttc_computed_for_closing_path():
    c = compute_conflict(ConflictInput(path="closing", distance_m=30.0, closing_speed_kmh=54.0))
    assert c.ttc_seconds is not None
    assert abs(c.ttc_seconds - 2.0) < 1e-6
    assert c.event_type == "ttc"
    assert c.severity == "high"


def test_ttc_not_computed_when_closing_too_small():
    c = compute_conflict(ConflictInput(path="closing", distance_m=10.0, closing_speed_kmh=0.4))
    assert c.ttc_seconds is None
    assert c.confidence < 0.5


def test_ttc_requires_data():
    c = compute_conflict(ConflictInput(path="closing"))
    assert c.ttc_seconds is None
    assert any("Insufficient" in n for n in c.notes)


def test_pet_computed_for_crossing_path():
    c = compute_conflict(ConflictInput(
        path="crossing",
        conflict_point_lat=22.0, conflict_point_lng=87.0,
        vehicle_a_lat=22.001, vehicle_a_lng=87.0, vehicle_a_speed_kmh=36.0,
        vehicle_b_lat=22.0, vehicle_b_lng=87.001, vehicle_b_speed_kmh=36.0))
    assert c.pet_seconds is not None
    assert c.event_type == "pet"


def test_pet_insufficient_data():
    c = compute_conflict(ConflictInput(path="crossing", vehicle_a_lat=22.0))
    assert c.pet_seconds is None


def test_classify_interaction_tags():
    tags = classify_interaction(decel_mps2=5.0, gap_m=12.0, relative_speed_kmh=30.0, crossing=True)
    assert "sudden_deceleration" in tags
    assert "close_following" in tags
    assert "crossing_conflict" in tags


def test_hotspot_recommendation_is_advisory():
    rec = hotspot_recommendation(6, "ttc")
    assert "advisory" in rec.lower()
    assert "speed" in rec.lower()
