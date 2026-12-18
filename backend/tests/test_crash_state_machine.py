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
