#!/usr/bin/env bash
# Starts the local API and Vite workspace. Ctrl+C stops both.
set -euo pipefail
cd "$(dirname "$0")/.."
if [ ! -x .venv/bin/uvicorn ] || [ ! -x frontend/node_modules/.bin/vite ]; then
  echo 'Local dependencies are missing. Run ./scripts/setup.sh first.' >&2
  exit 1
fi
[ -f .env ] || cp .env.example .env
. .venv/bin/activate
(cd backend && exec uvicorn app.main:app --host 0.0.0.0 --port 8000) &
BACKEND_PID=$!
trap 'kill "$BACKEND_PID" 2>/dev/null || true; wait "$BACKEND_PID" 2>/dev/null || true' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

ready=0
for ((i=0; i<30; i++)); do
  if ! kill -0 "$BACKEND_PID" 2>/dev/null; then break; fi
  if curl -fsS --max-time 1 http://127.0.0.1:8000/api/v1/health 2>/dev/null |
    python -c 'import json, sys; p = json.loads(sys.stdin.read() or "{}"); sys.exit(not (p.get("status") == "ok" and p.get("database", {}).get("ok") is True))'; then
    if kill -0 "$BACKEND_PID" 2>/dev/null; then ready=1; fi
    break
  fi
  sleep 1
done
if [ "$ready" != 1 ]; then
  echo 'The local API/database did not become ready. Check the backend logs and whether port 8000 is in use.' >&2
  exit 1
fi

echo '==> Workspace: http://localhost:5173 · API docs: http://localhost:8000/api/docs'
(cd frontend && exec npm run dev)
