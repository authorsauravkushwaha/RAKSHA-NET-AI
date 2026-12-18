# Crash detection
Runtime state machine: `backend/app/services/crash_detection.py`
States: NORMAL → SUSPECTED → CORROBORATING → VERIFIED → DISPATCH_PENDING → ACKNOWLEDGED → RESPONDING → RESOLVED (+ FALSE_ALARM terminal).
Verification requires ≥2 distinct independent signal classes or explicit operator confirmation. Fully unit-tested.
