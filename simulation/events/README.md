# Example event sequences
The verification-critical ordering is:
1. SUSPECTED (first signal) → 2. CORROBORATING/VERIFIED (second independent signal)
3. DISPATCH_PENDING (recommendation) → 4. ACKNOWLEDGED (dispatcher) → 5. RESPONDING → 6. RESOLVED
False-alarm branch: SUSPECTED --operator reject--> FALSE_ALARM (terminal, audited).
Replay these through the API; see `docs/demo-script.md`.
