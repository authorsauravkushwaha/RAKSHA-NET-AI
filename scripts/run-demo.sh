#!/usr/bin/env bash
# Boots backend (:8000) and frontend dev server (:5173) for the demo.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] || cp .env.example .env
. .venv/bin/activate
(cd backend && exec uvicorn app.main:app --host 0.0.0.0 --port 8000) &
BACKEND_PID=$!
trap 'kill $BACKEND_PID 2>/dev/null || true' EXIT
sleep 4
curl -sf localhost:8000/api/v1/health >/dev/null && echo "==> Backend healthy"
(cd frontend && exec npm run dev)
