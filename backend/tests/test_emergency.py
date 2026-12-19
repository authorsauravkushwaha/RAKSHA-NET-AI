from app.services import routing
from app.services.emergency import HospitalCandidate, score_hospitals


def fake_route_factory(times):
    """Deterministic route stub keyed by hospital id marker in lat value."""
    def route(o_lat, o_lng, d_lat, d_lng):
        # d_lat encodes the desired ETA for the test (d_lat = eta minutes)
        eta = float(d_lat)
        return {"provider": "test", "live": False, "distance_km": eta * 0.75, "duration_min": eta}
    return route


def test_unavailable_ed_rejected():
    route = fake_route_factory(None)
    hospitals = [HospitalCandidate(id="h1", name="Closed ED", lat=10, lng=10,
                                   ed_available=False, trauma_capability="I", capabilities=["ct_scan"])]
    scores = score_hospitals(hospitals, route, 0, 0)
    assert not scores[0].suitable
    assert any("Emergency department" in r for r in scores[0].rejections)


def test_no_trauma_rejected():
    route = fake_route_factory(None)
    hospitals = [HospitalCandidate(id="h1", name="Clinic", lat=10, lng=10,
                                   ed_available=True, trauma_capability="none", capabilities=[])]
    scores = score_hospitals(hospitals, route, 0, 0)
    assert not scores[0].suitable


def test_missing_required_capability_rejected():
    route = fake_route_factory(None)
    hospitals = [HospitalCandidate(id="h1", name="Basic Trauma", lat=10, lng=10,
                                   ed_available=True, trauma_capability="III", capabilities=["first_aid"])]
    scores = score_hospitals(hospitals, route, 0, 0, required_capabilities=["ct_scan", "ventilator"])
    assert not scores[0].suitable
    assert any("ct_scan" in r for r in scores[0].rejections)


def test_nearest_is_not_always_selected():
    """A closer but lower-capability facility must not outrank a slightly farther Level I centre."""
    route = fake_route_factory(None)
    hospitals = [
        # near: eta 5 min, trauma III
        HospitalCandidate(id="near", name="Rural Health Centre", lat=5, lng=5,
                          ed_available=True, trauma_capability="III", capabilities=["first_aid"]),
        # far: eta 35 min, trauma I with everything
        HospitalCandidate(id="far", name="Medical College", lat=35, lng=35,
                          ed_available=True, trauma_capability="I",
                          capabilities=["ct_scan", "ventilator", "blood_bank", "operation_theatre"]),
    ]
    scores = score_hospitals(hospitals, route, 0, 0, required_capabilities=["ct_scan"])
    near, far = next(s for s in scores if s.hospital_id == "near"), next(s for s in scores if s.hospital_id == "far")
    assert not near.suitable            # rejected: missing ct_scan
    assert far.suitable
    assert scores[0].hospital_id == "far"


def test_fallback_routing_is_labelled_not_live():
    route = routing.compute_route(22.33, 87.32, 22.42, 87.43)   # no OSRM_URL configured in tests
    assert route["provider"] == "fallback-haversine"
    assert route["live"] is False
    assert route["distance_km"] > 0 and route["duration_min"] > 0


# ---------------------------------------------------------------- v2 hardening
from datetime import datetime, timedelta, timezone  # noqa: E402

from app.services.emergency import (AmbulanceCandidate, HospitalScoringConfig,  # noqa: E402
                                    allocate_ambulances, rank_ambulances,
                                    trauma_level_value)


def test_time_score_is_stable_when_candidates_change():
    """Audit item 65: adding/removing a candidate must not change other scores."""
    route = fake_route_factory(None)
    a = HospitalCandidate(id="a", name="A", lat=10, lng=10, ed_available=True,
                          trauma_capability="I", capabilities=["ct_scan"])
    b = HospitalCandidate(id="b", name="B", lat=20, lng=20, ed_available=True,
                          trauma_capability="II", capabilities=["ct_scan"])
    alone = score_hospitals([a], route, 0, 0)[0].suitability
    together = next(s for s in score_hospitals([a, b], route, 0, 0) if s.hospital_id == "a").suitability
    assert abs(alone - together) < 1e-9


def test_capacity_and_diversion_are_respected():
    route = fake_route_factory(None)
    full = HospitalCandidate(id="full", name="Full", lat=10, lng=10, ed_available=True,
                             trauma_capability="I", capabilities=["ct_scan"],
                             ed_beds_available=0, ed_capacity=40)
    div = HospitalCandidate(id="div", name="Diverted", lat=10, lng=10, ed_available=True,
                            trauma_capability="I", capabilities=["ct_scan"],
                            ed_beds_available=8, ed_capacity=40, diversion=True)
    ok = HospitalCandidate(id="ok", name="Open", lat=10, lng=10, ed_available=True,
                           trauma_capability="II", capabilities=["ct_scan"],
                           ed_beds_available=6, ed_capacity=20)
    scores = {s.hospital_id: s for s in score_hospitals([full, div, ok], route, 0, 0)}
    assert not scores["full"].suitable
    assert not scores["div"].suitable
    assert scores["ok"].suitable


def test_stale_capability_data_is_rejected():
    route = fake_route_factory(None)
    old = HospitalCandidate(id="h", name="H", lat=10, lng=10, ed_available=True,
                            trauma_capability="II", capabilities=["ct_scan"],
                            capabilities_updated_at=datetime.now(timezone.utc) - timedelta(days=400))
    scores = score_hospitals([old], route, 0, 0, required_capabilities=["ct_scan"])
    assert not scores[0].suitable
    assert any("verified" in r for r in scores[0].rejections)


def test_trauma_mapping_is_country_specific():
    in_cfg = HospitalScoringConfig(country="IN")
    ke_cfg = HospitalScoringConfig(country="KE")
    assert trauma_level_value("medical_college", in_cfg) == 1.0
    assert trauma_level_value("level_6", ke_cfg) == 1.0
    assert trauma_level_value("level_6", in_cfg) == 0.0        # not an Indian category


def test_weights_are_configurable_and_normalised_by_the_api():
    route = fake_route_factory(None)
    h = HospitalCandidate(id="h", name="H", lat=10, lng=10, ed_available=True,
                          trauma_capability="I", capabilities=[])
    fast_only = HospitalScoringConfig(weights={"time": 1.0, "trauma": 0.0,
                                               "availability": 0.0, "capabilities": 0.0})
    score = score_hospitals([h], route, 0, 0, config=fast_only)[0]
    assert score.suitability == round(score.components["time"], 3)
    assert score.weights_version.startswith("lifebridge-default")


def test_ambulance_matching_prefers_required_capabilities():
    route = fake_route_factory(None)
    basic = AmbulanceCandidate(id="basic", code="B1", lat=0, lng=0, capabilities=["bls"],
                               last_location_update=datetime.now(timezone.utc))
    advanced = AmbulanceCandidate(id="advanced", code="A1", lat=12, lng=12,
                                  capabilities=["als", "ventilator"],
                                  last_location_update=datetime.now(timezone.utc))
    ranked = rank_ambulances([basic, advanced], 0, 0, route,
                             required_capabilities=["ventilator"])
    assert ranked[0].ambulance.id == "advanced"
    assert ranked[0].capability_match == 1.0


def test_stale_ambulance_position_is_flagged():
    route = fake_route_factory(None)
    stale = AmbulanceCandidate(id="s", code="S1", lat=0, lng=0, capabilities=[],
                               last_location_update=datetime.now(timezone.utc) - timedelta(hours=2))
    ranked = rank_ambulances([stale], 0, 0, route)
    assert ranked[0].stale_position is True


def test_multi_incident_allocation_respects_priority_and_shortfall():
    route = fake_route_factory(None)
    units = [AmbulanceCandidate(id=f"a{i}", code=f"A{i}", lat=i, lng=i, capabilities=["bls"],
                                last_location_update=datetime.now(timezone.utc))
             for i in range(2)]
    allocations = allocate_ambulances(units, [
        {"incident_id": "low", "lat": 5, "lng": 5, "priority": 2, "casualties": 1},
        {"incident_id": "high", "lat": 1, "lng": 1, "priority": 1, "casualties": 3},
    ], route)
    assert allocations[0]["incident_id"] == "high"
    assert len(allocations[0]["units"]) == 2
    assert allocations[1]["shortfall"] == 1


def test_fallback_route_exposes_geometry_alternatives_and_traffic_model():
    route = routing.compute_route(22.33, 87.32, 22.42, 87.43, road_class="urban_arterial",
                                  congestion="heavy", alternates=2)
    assert route["live"] is False
    assert route["geometry_source"] == "estimate"
    assert len(route["geometry"]) >= 2
    assert len(route["alternatives"]) == 2
    assert route["speed_model"]["congestion"] == "heavy"
    assert all(a["duration_min"] >= route["duration_min"] for a in route["alternatives"])


def test_closures_change_the_route_estimate():
    base = routing.compute_route(22.33, 87.32, 22.42, 87.43)
    closure = routing.Closure(lat=22.375, lng=87.375, radius_m=3000)
    blocked = routing.compute_route(22.33, 87.32, 22.42, 87.43, closures=[closure])
    assert blocked["closures_avoided"] == 1
    assert blocked["distance_km"] > base["distance_km"]


def test_road_class_speeds_differ():
    highway = routing.compute_route(22.33, 87.32, 22.42, 87.43, road_class="national_highway")
    rural = routing.compute_route(22.33, 87.32, 22.42, 87.43, road_class="rural_road")
    assert rural["duration_min"] > highway["duration_min"]
