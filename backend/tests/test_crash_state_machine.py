import pytest

from app.services.crash_detection import (InvalidTransition, can_transition,
                                          evaluate_verification, transition)


def test_happy_path_transitions():
    assert transition("NORMAL", "SUSPECTED") == "SUSPECTED"
    assert transition("SUSPECTED", "CORROBORATING") == "CORROBORATING"
    assert transition("CORROBORATING", "VERIFIED") == "VERIFIED"
    assert transition("VERIFIED", "DISPATCH_PENDING") == "DISPATCH_PENDING"
    assert transition("DISPATCH_PENDING", "ACKNOWLEDGED") == "ACKNOWLEDGED"
    assert transition("ACKNOWLEDGED", "RESPONDING") == "RESPONDING"
    assert transition("RESPONDING", "RESOLVED") == "RESOLVED"


def test_illegal_transition_rejected():
    with pytest.raises(InvalidTransition):
        transition("NORMAL", "VERIFIED")
    with pytest.raises(InvalidTransition):
        transition("RESOLVED", "SUSPECTED")
    with pytest.raises(InvalidTransition):
        transition("FALSE_ALARM", "VERIFIED")


def test_verification_requires_two_independent_signals():
    one = evaluate_verification("SUSPECTED", ["deceleration"])
    assert one.new_state == "CORROBORATING" and not one.verified
    two = evaluate_verification("CORROBORATING", ["deceleration", "impact"])
    assert two.new_state == "VERIFIED" and two.verified


def test_duplicate_signal_type_counts_once():
    d = evaluate_verification("SUSPECTED", ["deceleration", "deceleration"])
    assert d.independent_signals == 1 and d.new_state == "CORROBORATING"


def test_operator_confirm_verifies_without_signals():
    d = evaluate_verification("SUSPECTED", [], operator_confirmed=True)
    assert d.new_state == "VERIFIED" and d.verified


def test_non_corroboration_signals_ignored():
    d = evaluate_verification("SUSPECTED", ["weather", "noise"])
    assert d.independent_signals == 0 and d.new_state == "SUSPECTED"


def test_can_transition_matches_table():
    assert can_transition("VERIFIED", "FALSE_ALARM")  # operator may reject a verified incident
    assert not can_transition("RESOLVED", "RESPONDING")


# ---------------------------------------------------------------- v2 hardening
from datetime import datetime, timedelta, timezone  # noqa: E402

from app.services.crash_detection import (EvidenceRecord, estimate_severity,  # noqa: E402
                                          estimate_victims, evidence_is_fresh,
                                          fuse_evidence, sign_evidence,
                                          verify_device_signature)


def _rec(signal="camera", device="CAM-1", conf=0.7, age_s=5, **kw):
    return EvidenceRecord(signal_type=signal, device_id=device, confidence=conf,
                          observed_at=datetime.now(timezone.utc) - timedelta(seconds=age_s), **kw)


def test_two_signals_from_one_device_are_not_independent():
    """Audit item 43: independence is per physical device, not per signal type."""
    d = evaluate_verification("SUSPECTED", [_rec("camera", "CAM-1"), _rec("impact", "CAM-1")])
    assert d.independent_signals == 1
    assert d.new_state == "CORROBORATING"


def test_two_signals_from_two_devices_verify():
    d = evaluate_verification("SUSPECTED", [_rec("camera", "CAM-1"), _rec("impact", "BOX-7")])
    assert d.independent_signals == 2
    assert d.new_state == "VERIFIED"


def test_stale_evidence_is_ignored():
    """Audit item 45: weeks-old evidence cannot verify a new incident."""
    stale = _rec("impact", "BOX-7", age_s=60 * 60 * 24 * 30)
    d = evaluate_verification("SUSPECTED", [stale, _rec("camera", "CAM-1")])
    assert d.independent_signals == 1
    assert d.new_state == "CORROBORATING"
    assert d.dropped["stale"] == 1
    assert evidence_is_fresh(stale.observed_at) is False


def test_confidence_is_fused_not_counted():
    """Audit item 46: two weak sources are not equivalent to one strong one."""
    weak = fuse_evidence([_rec("camera", "A", 0.4), _rec("impact", "B", 0.4)])
    strong = fuse_evidence([_rec("camera", "A", 0.95), _rec("impact", "B", 0.9)])
    assert weak["independent_sources"] == strong["independent_sources"] == 2
    assert strong["fused_confidence"] > weak["fused_confidence"]


def test_unsigned_evidence_can_be_rejected():
    records = [_rec("camera", "A", signature_valid=False), _rec("impact", "B", signature_valid=True)]
    d = evaluate_verification("SUSPECTED", records, require_signature=True)
    assert d.independent_signals == 1
    assert d.dropped["unverified_signature"] == 1


def test_resolved_and_false_alarm_are_terminal():
    """Audit items 48/49: verification cannot reopen or regress a closed incident."""
    resolved = evaluate_verification("RESOLVED", [_rec("camera", "A"), _rec("impact", "B")],
                                     operator_confirmed=True)
    assert resolved.new_state == "RESOLVED"
    rejected = evaluate_verification("FALSE_ALARM", [_rec("camera", "A"), _rec("impact", "B")])
    assert rejected.new_state == "FALSE_ALARM"


def test_dispatch_lifecycle_is_preserved_on_operator_confirmation():
    d = evaluate_verification("DISPATCH_PENDING", [], operator_confirmed=True)
    assert d.new_state == "DISPATCH_PENDING" and d.verified


def test_signature_round_trip():
    secret = "device-secret"
    payload = b'{"signal_type":"impact"}'
    sig = sign_evidence(secret, payload)
    assert verify_device_signature(secret, payload, sig)
    assert not verify_device_signature(secret, payload, "00" * 32)
    assert not verify_device_signature(None, payload, sig)


def test_severity_and_victim_estimates_are_evidence_bounded():
    impact_only = estimate_severity([_rec("impact", "BOX-7", 0.8)])
    with_camera = estimate_severity([_rec("impact", "BOX-7", 0.8), _rec("camera", "CAM-1", 0.8)])
    decel_only = estimate_severity([_rec("deceleration", "OBD-1", 0.8)])
    assert impact_only["severity"] == "moderate"
    assert with_camera["severity"] == "major"
    assert decel_only["severity"] == "minor"
    assert estimate_victims([_rec("camera", "CAM-1")]) is None      # no guessing
    assert estimate_victims([_rec("impact", "BOX-7")], vehicles_involved=2) == 1
