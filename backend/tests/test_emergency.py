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
