#!/usr/bin/env bash
# RAKSHA-NET AI — one-time local setup (Linux/macOS). Idempotent.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "==> RAKSHA-NET AI setup"
command -v python3 >/dev/null || { echo "python3 >= 3.11 required"; exit 1; }
command -v node >/dev/null || { echo "node >= 18 required"; exit 1; }

if [ ! -f .env ]; then
  cp .env.example .env
  echo "==> .env created from .env.example — edit secrets before production use"
fi

echo "==> Python virtualenv (.venv)"
python3 -m venv .venv
. .venv/bin/activate
pip install --upgrade pip >/dev/null
pip install -r backend/requirements.txt

echo "==> Backend database (SQLite dev default; PostgreSQL in prod via DATABASE_URL)"
cd backend
if [ "${USE_ALEMBIC:-0}" = "1" ]; then
  python -m alembic upgrade head
else
  python -c "from app.core.database import Base, engine; Base.metadata.create_all(engine)"
  echo "    tables ensured via create_all (dev). Set USE_ALEMBIC=1 for migration flow."
fi
cd ..

echo "==> Frontend dependencies"
cd frontend && npm install && cd ..

echo "==> Done. Start with: ./scripts/run-demo.sh"
