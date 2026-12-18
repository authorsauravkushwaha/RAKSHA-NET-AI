#!/usr/bin/env bash
set -euo pipefail
BASE="${1:-http://localhost:8000}"
echo "== /api/v1/health"; curl -sf "$BASE/api/v1/health" | python3 -m json.tool
echo "== /api/v1/openapi.json paths:"; curl -sf "$BASE/api/v1/openapi.json" | python3 -c "import sys,json; print(len(json.load(sys.stdin)['paths']), 'paths')"
echo "== login (demo authority)"
TOKEN=$(curl -sf -X POST "$BASE/api/v1/auth/login" -H 'Content-Type: application/json' -d '{"email":"authority@raksha-net.demo","password":"Authority@Raksha123"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")
echo "== analytics overview"; curl -sf "$BASE/api/v1/analytics/overview?days=7" -H "Authorization: Bearer $TOKEN" | python3 -m json.tool | head -8
echo "All checks passed."
