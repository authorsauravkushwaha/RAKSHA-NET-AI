"""
ImpactGuard — crash-incident state machine and multi-signal verification.

A crash is never assumed from a single signal. Verification requires either
>=2 independent corroborating evidence signals or an authorized human operator
confirmation. Every transition is validated and audited by callers.
"""
from __future__ import annotations

from dataclasses import dataclass

STATES = ("NORMAL", "SUSPECTED", "CORROBORATING", "VERIFIED", "DISPATCH_PENDING",
          "ACKNOWLEDGED", "RESPONDING", "RESOLVED", "FALSE_ALARM")

# Legal transitions for the incident state machine.
TRANSITIONS: dict[str, set[str]] = {
    "NORMAL": {"SUSPECTED"},
    "SUSPECTED": {"CORROBORATING", "VERIFIED", "FALSE_ALARM", "RESOLVED"},
    "CORROBORATING": {"VERIFIED", "FALSE_ALARM", "SUSPECTED", "RESOLVED"},
    "VERIFIED": {"DISPATCH_PENDING", "ACKNOWLEDGED", "FALSE_ALARM", "RESOLVED"},
    "DISPATCH_PENDING": {"ACKNOWLEDGED", "RESPONDING", "RESOLVED"},
    "ACKNOWLEDGED": {"RESPONDING", "DISPATCH_PENDING", "RESOLVED"},
    "RESPONDING": {"RESOLVED", "ACKNOWLEDGED"},
    "RESOLVED": set(),
    "FALSE_ALARM": set(),
}

# Evidence signal types considered independent corroboration.
CORROBORATION_SIGNALS = {"deceleration", "impact", "camera", "radar", "manual_report", "connected_vehicle"}


class InvalidTransition(Exception):
    pass


def can_transition(current: str, target: str) -> bool:
    return target in TRANSITIONS.get(current, set())


def transition(current: str, target: str) -> str:
    if not can_transition(current, target):
        raise InvalidTransition(f"Illegal incident transition {current} -> {target}")
    return target


@dataclass
class VerificationDecision:
    new_state: str
    verified: bool
    independent_signals: int
    reason: str


def evaluate_verification(current_state: str, evidence_signal_types: list[str],
                          operator_confirmed: bool = False) -> VerificationDecision:
    """Decide whether a SUSPECTED/CORROBORATING incident is VERIFIED.

    Rules (documented, deterministic):
      1. Human operator confirmation => VERIFIED (with audit trail).
      2. >= 2 distinct independent corroboration signals => VERIFIED.
      3. Exactly 1 independent signal => CORROBORATING (awaits more evidence).
      4. 0 signals => stays SUSPECTED.
    """
    distinct = {s for s in evidence_signal_types if s in CORROBORATION_SIGNALS}
    n = len(distinct)

    if operator_confirmed and current_state in ("SUSPECTED", "CORROBORATING", "VERIFIED", "DISPATCH_PENDING"):
        return VerificationDecision("VERIFIED", True, n, "Authorized operator confirmed the incident")

    if current_state == "FALSE_ALARM":
        return VerificationDecision("FALSE_ALARM", False, n, "Incident already rejected as false alarm")

    if n >= 2:
        return VerificationDecision("VERIFIED", True, n,
                                    f"{n} independent corroborating signals: {sorted(distinct)}")
    if n == 1:
        return VerificationDecision("CORROBORATING", False, n,
                                    f"Single signal '{sorted(distinct)}' — awaiting corroboration or operator decision")
    return VerificationDecision("SUSPECTED", False, 0, "No corroborating evidence yet")
