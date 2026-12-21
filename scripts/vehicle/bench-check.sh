#!/usr/bin/env bash
# Offline reference SDK smoke test. Fixtures are synthetic; never ingest them.
set -euo pipefail
cd "$(dirname "$0")/../.."
command -v python3 >/dev/null || { echo 'Python 3 is required.' >&2; exit 1; }
echo 'Checking three synthetic reference payloads offline (no telemetry is sent).'
python3 vehicle/sdk/python/emit_samples.py 3 | python3 vehicle/conformance/check.py
echo 'Reference payload check passed. This is not a hardware or deployment approval.'
