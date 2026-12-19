from datetime import datetime, timedelta, timezone

import pytest

from app.services.near_miss import (ConflictInput, aggregate_hotspot, cell_key,
                                    classify_interaction, compute_conflict,
                                    dedup_fingerprint, hotspot_recommendation,
                                    severity_from_pet, severity_from_ttc)


# ------------------------------------------------------------------ TTC
def test_ttc_computed_for_closing_path():
    c = compute_conflict(ConflictInput(path="closing", distance_m=30.0, closing_speed_kmh=54.0))
    assert c.ttc_seconds is not None
    assert abs(c.ttc_seconds - 2.0) < 1e-6
    assert c.event_type == "ttc"
    assert c.severity == "high"


def test_ttc_uses_relative_acceleration():
    """A closing vehicle already braking must not be scored as constant-speed."""
    constant = compute_conflict(ConflictInput(path="closing", distance_m=30.0, closing_speed_kmh=54.0))
    braking = compute_conflict(ConflictInput(path="closing", distance_m=30.0, closing_speed_kmh=54.0,
                                             relative_accel_mps2=-2.0))
    assert braking.ttc_seconds > constant.ttc_seconds
    assert "relative accel" in " ".join(braking.notes)


def test_ttc_not_computed_when_closing_too_small():
    c = compute_conflict(ConflictInput(path="closing", distance_m=10.0, closing_speed_kmh=0.4))
    assert c.ttc_seconds is None
    assert c.confidence < 0.5


def test_ttc_requires_data():
    c = compute_conflict(ConflictInput(path="closing"))
    assert c.ttc_seconds is None
    assert any("Insufficient" in n for n in c.notes)


# ------------------------------------------------------------------ PET
def test_arrival_gap_is_not_reported_as_pet():
    """Straight-line arrival estimates must never be labelled PET (audit item 28)."""
    c = compute_conflict(ConflictInput(
        path="crossing",
        conflict_point_lat=22.0, conflict_point_lng=87.0,
        vehicle_a_lat=22.001, vehicle_a_lng=87.0, vehicle_a_speed_kmh=36.0,
        vehicle_b_lat=22.0, vehicle_b_lng=87.001, vehicle_b_speed_kmh=36.0))
    assert c.pet_seconds is None
    assert c.arrival_gap_seconds is not None
    assert any("NOT a Post-Encroachment Time" in n for n in c.notes)


def test_pet_uses_observed_passage_times():
    now = datetime.now(timezone.utc)
    c = compute_conflict(ConflictInput(
        path="crossing",
        vehicle_a_passage_at=now,
        vehicle_b_passage_at=now + timedelta(seconds=0.8)))
    assert abs(c.pet_seconds - 0.8) < 1e-6
    assert c.event_type == "pet"


def test_pet_severity_scale_differs_from_ttc():
    """0.8 s is 'high' for PET but only 'moderate' for TTC."""
    assert severity_from_pet(0.8) == "high"
    assert severity_from_ttc(0.8) == "severe"
    assert severity_from_pet(3.0) == "low"
    assert severity_from_ttc(3.0) == "moderate"


def test_confidence_is_propagated_from_uncertainty():
    now = datetime.now(timezone.utc)
    precise = compute_conflict(ConflictInput(
        path="crossing", vehicle_a_passage_at=now,
        vehicle_b_passage_at=now + timedelta(seconds=2.0),
        time_sigma_s=0.05))
    coarse = compute_conflict(ConflictInput(
        path="crossing", vehicle_a_passage_at=now,
        vehicle_b_passage_at=now + timedelta(seconds=2.0),
        time_sigma_s=2.0))
    assert precise.confidence > coarse.confidence
    assert precise.confidence_basis["formula"].startswith("completeness")


# ------------------------------------------------------------ interactions
def test_classify_interaction_requires_geometry_for_overtake():
    tags = classify_interaction(decel_mps2=5.0, gap_m=12.0, relative_speed_kmh=30.0, crossing=True)
    assert "sudden_deceleration" in tags
    assert "close_following" in tags
    assert "crossing_conflict" in tags
    assert "dangerous_overtake" not in tags            # no heading/lateral evidence
    assert "close_pass_unclassified" in tags


def test_classify_interaction_flags_dangerous_overtake_with_geometry():
    tags = classify_interaction(decel_mps2=4.6, gap_m=9.0, relative_speed_kmh=25.0,
                                heading_diff_deg=5.0, lateral_offset_m=0.6,
                                lane_count=2, same_direction=True)
    assert "dangerous_overtake" in tags
    assert "close_pass" in tags


def test_head_on_risk_detected():
    tags = classify_interaction(decel_mps2=3.0, gap_m=40.0, relative_speed_kmh=60.0,
                                heading_diff_deg=175.0)
    assert "head_on_risk" in tags


# --------------------------------------------------------------- dedup
def test_dedup_fingerprint_is_stable_inside_window():
    when = datetime(2026, 12, 19, 10, 0, 5, tzinfo=timezone.utc)
    a = dedup_fingerprint(road_segment_id="seg", event_type="ttc", vehicle_a="A",
                          vehicle_b="B", occurred_at=when, bucket_seconds=30)
    b = dedup_fingerprint(road_segment_id="seg", event_type="ttc", vehicle_a="B",
                          vehicle_b="A", occurred_at=when + timedelta(seconds=3),
                          bucket_seconds=30)
    c = dedup_fingerprint(road_segment_id="seg", event_type="ttc", vehicle_a="A",
                          vehicle_b="B", occurred_at=when + timedelta(seconds=90),
                          bucket_seconds=30)
    assert a == b
    assert a != c


# ------------------------------------------------------------- hotspots
def test_cell_keys_split_a_long_segment():
    assert cell_key(22.3000, 87.3000) != cell_key(22.3400, 87.3000)
    assert cell_key(22.3000, 87.3000) == cell_key(22.30001, 87.30001)


def test_hotspot_uses_verified_events_and_frequency_dominance():
    now = datetime.now(timezone.utc)
    events = [
        {"event_type": "ttc", "severity": "high", "occurred_at": now - timedelta(days=1),
         "verification_status": "verified"},
        {"event_type": "ttc", "severity": "moderate", "occurred_at": now - timedelta(days=2),
         "verification_status": "verified"},
        {"event_type": "pet", "severity": "severe", "occurred_at": now - timedelta(days=3),
         "verification_status": "verified"},
        {"event_type": "pet", "severity": "severe", "occurred_at": now,
         "verification_status": "unverified"},
        {"event_type": "pet", "severity": "severe", "occurred_at": now,
         "verification_status": "rejected"},
    ]
    summary = aggregate_hotspot(events, exposure_passes=10000, now=now)
    assert summary["verified_events"] == 3
    assert summary["dominant_event_type"] == "ttc"      # frequency, not newest
    assert summary["event_type_counts"] == {"ttc": 2, "pet": 1}
    assert summary["verified_rate_per_1000_passes"] == pytest.approx(0.3)
    # decay: older events weigh less, so the expected weight is below the raw sum
    assert 0 < summary["decayed_weight"] < 9


def test_hotspot_without_exposure_does_not_claim_a_rate():
    summary = aggregate_hotspot([], exposure_passes=0)
    assert summary["verified_rate_per_1000_passes"] is None
    assert "NOT a rate" in summary["exposure_note"]


def test_hotspot_recommendation_is_advisory():
    rec = hotspot_recommendation(6, "ttc")
    assert "advisory" in rec.lower()
    assert "speed" in rec.lower()
