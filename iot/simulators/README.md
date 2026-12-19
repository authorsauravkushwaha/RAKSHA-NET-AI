# Simulators / virtual fleet
1. Backend scenario engine: `backend/app/services/simulation.py` (8 scenarios, API-driven).
2. Telemetry fuzzer: `python simulation/generators/telemetry_fuzzer.py --help`
3. Offline replay: post captured JSONL into `POST /api/v1/telemetry` with `raw_source=uploaded`.
4. In-vehicle SDK sample emitter: `python vehicle/sdk/python/emit_samples.py 3 > out.jsonl`
   (validates against `vehicle/conformance/check.py`).
