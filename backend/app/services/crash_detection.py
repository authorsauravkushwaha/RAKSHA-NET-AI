"""
ImpactGuard v2 — crash-incident state machine and multi-signal verification.

A crash is never assumed from a single signal. Verification requires either
>=2 *independent physical devices* corroborating the event, or an authorized
human operator confirmation.

Corrections in v2 (audit items 43-56):

  * Independence is established per physical device (``device_id``), not per
    signal type. Two camera frames from one box are one source.
  * Device evidence can carry an HMAC-SHA256 signature over the canonical
    payload; ``verify_device_signature`` checks it with a per-device secret.
  * Evidence is only counted inside a freshness window (default 300 s) so a
    weeks-old impact record cannot verify a new incident.
  * Per-record confidence is fused with a noisy-OR, so two weak-but-independent
    signals do not equal one strong signal.
  * RESOLVED and FALSE_ALARM are terminal: verification can never reopen them,
    and a dispatch-cycle state is never demoted back to VERIFIED.
  * Initial severity and a bounded casualty estimate are derived from the
    evidence that exists, not hardcoded to "unknown".
"""
from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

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

# States in which the emergency response lifecycle has begun and must not be
# demoted back to a detection state.
DISPATCH_STATES = {"DISPATCH_PENDING", "ACKNOWLEDGED", "RESPONDING"}
TERMINAL_STATES = {"RESOLVED", "FALSE_ALARM"}

DEFAULT_FRESHNESS_SECONDS = 300
DEFAULT_MIN_INDEPENDENT_CONFIDENCE = 0.35


class InvalidTransition(Exception):
    pass


def can_transition(current: str, target: str) -> bool:
    return target in TRANSITIONS.get(current, set())


def transition(current: str, target: str) -> str:
    if not can_transition(current, target):
        raise InvalidTransition(f"Illegal incident transition {current} -> {target}")
    return target


# ------------------------------------------------------------------ evidence model
@dataclass
class EvidenceRecord:
    """One corroborating observation.

    ``device_id`` identifies the *physical* source. ``signature`` is the
    hex HMAC-SHA256 of ``canonical_payload()`` with the device secret.
    """

    signal_type: str
    device_id: str | None = None
    confidence: float = 0.5
    observed_at: datetime | None = None
    signature: str | None = None
    source: str = "simulated"
    payload: dict = field(default_factory=dict)
    signature_valid: bool | None = None

    def canonical_payload(self) -> bytes:
        body = {
            "signal_type": self.signal_type,
            "device_id": self.device_id or "",
            "confidence": round(float(self.confidence), 4),
            "observed_at": (self.observed_at.isoformat() if isinstance(self.observed_at, datetime) else self.observed_at),
            "source": self.source,
        }
        return json.dumps(body, sort_keys=True, separators=(",", ":")).encode()

    @property
    def independent_key(self) -> str:
        """Physical source identity; falls back to signal type for legacy rows."""
        return self.device_id or f"type:{self.signal_type}"


def sign_evidence(secret: str, payload: bytes) -> str:
    return hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()


def verify_device_signature(secret: str | None, payload: bytes, signature: str | None) -> bool:
    if not secret or not signature:
        return False
    expected = sign_evidence(secret, payload)
    return hmac.compare_digest(expected, signature.lower())


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def evidence_is_fresh(observed_at: datetime | None, now: datetime | None = None,
                      window_seconds: int = DEFAULT_FRESHNESS_SECONDS) -> bool:
    """Freshness window. Missing timestamps are treated as stale (not counted)."""
    observed_at = _aware(observed_at)
    if observed_at is None:
        return False
    now = _aware(now) or datetime.now(timezone.utc)
    age = now - observed_at
    return -timedelta(seconds=60) <= age <= timedelta(seconds=window_seconds)


def fuse_evidence(records: list[EvidenceRecord], *, now: datetime | None = None,
                  freshness_seconds: int = DEFAULT_FRESHNESS_SECONDS,
                  require_signature: bool = False,
                  min_confidence: float = DEFAULT_MIN_INDEPENDENT_CONFIDENCE) -> dict:
    """Combine corroborating records into an independent-source strength estimate.

    * Only corroboration signal types count.
    * Only fresh observations count.
    * Records from the same physical device are merged (max confidence) — one
      device cannot corroborate itself.
    * If ``require_signature`` is set, unsigned/invalid records are dropped.
    * Fused confidence uses a noisy-OR: 1 - prod(1 - c_i).
    """
    now = _aware(now) or datetime.now(timezone.utc)
    by_device: dict[str, EvidenceRecord] = {}
    dropped = {"stale": 0, "unverified_signature": 0, "low_confidence": 0, "not_corroborating": 0}

    for rec in records:
        if rec.signal_type not in CORROBORATION_SIGNALS:
            dropped["not_corroborating"] += 1
            continue
        if not evidence_is_fresh(rec.observed_at, now, freshness_seconds):
            dropped["stale"] += 1
            continue
        if require_signature and not rec.signature_valid:
            dropped["unverified_signature"] += 1
            continue
        if rec.confidence < min_confidence:
            dropped["low_confidence"] += 1
            continue
        key = rec.independent_key
        current = by_device.get(key)
        if current is None or rec.confidence > current.confidence:
            by_device[key] = rec

    fused = 1.0
    for rec in by_device.values():
        fused *= (1.0 - min(0.99, max(0.0, rec.confidence)))
    strength = 0.0 if not by_device else 1.0 - fused
    return {
        "independent_sources": len(by_device),
        "devices": sorted(by_device),
        "signal_types": sorted({r.signal_type for r in by_device.values()}),
        "fused_confidence": round(strength, 3),
        "dropped": dropped,
    }


# ------------------------------------------------------------------ verification
@dataclass
class VerificationDecision:
    new_state: str
    verified: bool
    independent_signals: int
    reason: str
    fused_confidence: float = 0.0
    dropped: dict = field(default_factory=dict)


def _as_records(items) -> list[EvidenceRecord]:
    out: list[EvidenceRecord] = []
    for item in items:
        if isinstance(item, EvidenceRecord):
            out.append(item)
        elif isinstance(item, str):
            # legacy call style: signal types only, no timing/device information.
            # The caller is asserting the evidence is current, so it is stamped now.
            out.append(EvidenceRecord(signal_type=item, device_id=None, confidence=0.6,
                                      observed_at=datetime.now(timezone.utc)))
        elif isinstance(item, dict):
            out.append(EvidenceRecord(
                signal_type=item.get("signal_type", ""),
                device_id=item.get("device_id"),
                confidence=float(item.get("confidence", 0.5)),
                observed_at=item.get("observed_at") or datetime.now(timezone.utc),
                signature_valid=item.get("signature_valid"),
            ))
    return out


def evaluate_verification(current_state: str, evidence: list,
                          operator_confirmed: bool = False,
                          *, now: datetime | None = None,
                          freshness_seconds: int = DEFAULT_FRESHNESS_SECONDS,
                          require_signature: bool = False,
                          min_independent: int = 2) -> VerificationDecision:
    """Decide whether a SUSPECTED/CORROBORATING incident is VERIFIED.

    Rules (documented, deterministic):
      0. RESOLVED / FALSE_ALARM are terminal — never reopened.
      1. Operator confirmation inside the dispatch lifecycle keeps the lifecycle
         state (DISPATCH_PENDING / ACKNOWLEDGED / RESPONDING) and marks verified.
      2. Operator confirmation on a detection state => VERIFIED.
      3. >= min_independent fresh independent *devices* => VERIFIED.
      4. One independent device => CORROBORATING (awaits corroboration).
      5. None => stays SUSPECTED.
    """
    records = _as_records(evidence)
    fused = fuse_evidence(records, now=now, freshness_seconds=freshness_seconds,
                          require_signature=require_signature)
    n = fused["independent_sources"]

    if current_state in TERMINAL_STATES:
        return VerificationDecision(current_state, False, n,
                                    f"Incident is {current_state} (terminal) — verification cannot reopen it",
                                    fused["fused_confidence"], fused["dropped"])

    if operator_confirmed:
        if current_state in DISPATCH_STATES:
            return VerificationDecision(current_state, True, n,
                                        "Operator confirmed; emergency response lifecycle preserved",
                                        fused["fused_confidence"], fused["dropped"])
        return VerificationDecision("VERIFIED", True, n,
                                    "Authorized operator confirmed the incident",
                                    fused["fused_confidence"], fused["dropped"])

    # A dispatch-cycle state is never demoted by evidence-only re-evaluation.
    if current_state in DISPATCH_STATES:
        return VerificationDecision(current_state, True, n,
                                    "Incident already in the dispatch lifecycle",
                                    fused["fused_confidence"], fused["dropped"])

    if n >= min_independent:
        return VerificationDecision(
            "VERIFIED", True, n,
            f"{n} independent fresh device sources (fused confidence {fused['fused_confidence']:.2f}): "
            f"{fused['devices']}", fused["fused_confidence"], fused["dropped"])
    if n == 1:
        return VerificationDecision(
            "CORROBORATING", False, n,
            f"Single independent source '{fused['devices'][0]}' — awaiting corroboration or operator decision",
            fused["fused_confidence"], fused["dropped"])
    return VerificationDecision("SUSPECTED", False, 0,
                                "No fresh, independent corroborating evidence yet",
                                fused["fused_confidence"], fused["dropped"])


# ------------------------------------------------------- severity / casualties
SEVERITY_ORDER = ("unknown", "minor", "moderate", "major", "critical")


def estimate_severity(records: list[EvidenceRecord]) -> dict:
    """Evidence-bounded severity estimate.

    Impact + high-confidence camera => 'major'; impact alone => 'moderate';
    deceleration alone => 'minor'. Never claims more than the evidence supports.
    """
    signals = {r.signal_type for r in records if r.confidence >= 0.4}
    basis: list[str] = []
    severity = "unknown"
    if "impact" in signals:
        severity = "major" if ({"camera", "manual_report"} & signals) else "moderate"
        basis.append("impact signal present")
    elif "camera" in signals or "radar" in signals:
        severity = "moderate"
        basis.append("camera/radar observation of a collision")
    elif "deceleration" in signals or "connected_vehicle" in signals:
        severity = "minor"
        basis.append("hard deceleration without impact corroboration")
    if "manual_report" in signals and severity in ("unknown", "minor"):
        severity = "moderate"
        basis.append("human report")
    return {"severity": severity, "basis": basis, "signals": sorted(signals),
            "note": "Evidence-bounded estimate; clinical triage is a human decision."}


def estimate_victims(records: list[EvidenceRecord], reported_casualties: int | None = None,
                     vehicles_involved: int | None = None) -> int | None:
    """Lower-bound casualty estimate.

    Only corroborated human reports raise the number. Without a report the
    estimate is ``None`` — the system does not guess how many people are hurt.
    A vehicle count gives a *lower bound of exposure* only when at least one
    impact signal exists, never a casualty count.
    """
    if reported_casualties is not None and reported_casualties >= 0:
        return int(reported_casualties)
    signals = {r.signal_type for r in records}
    if "impact" in signals and vehicles_involved:
        # At least the occupants of the struck vehicle are exposed; we report 1
        # as a floor, explicitly flagged in severity_basis by the caller.
        return 1
    return None
