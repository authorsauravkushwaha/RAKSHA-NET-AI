#!/usr/bin/env bash
# Compile the firmware protocol layer on the host and validate emitted payloads
# against data/schemas/telemetry-event.schema.json-compatible rules.
# Honest scope: proves the payload/queue/back-off logic; does NOT prove the pins,
# radios or sensors work — that needs a bench test on a real ESP32.
set -euo pipefail
cd "$(dirname "$0")"
g++ -std=c++11 -Wall -Wextra -Werror -O2 -fsanitize=address,undefined -o /tmp/raksha_protocol_test test_protocol.cpp
/tmp/raksha_protocol_test > /tmp/raksha_payloads.txt
python3 validate_payloads.py /tmp/raksha_payloads.txt
