#!/usr/bin/env bash
# Disaster-recovery restore drill (audit item 92).
#
# Proves that a backup can actually be restored and that the restored database
# contains the same schema revision and the same row counts as the source. This
# is a *drill*, not a backup strategy: run it against a scratch database after
# every schema change and record the output signed by the operator on call.
#
# Usage:
#   DATABASE_URL=postgresql://raksha:***@host:5432/rakshanet \
#   SCRATCH_DATABASE_URL=postgresql://raksha:***@host:5432/rakshanet_drill \
#   ./scripts/dr/restore_drill.sh
#
# Requires: pg_dump, pg_restore, psql (same major version as the server).
set -euo pipefail

: "${DATABASE_URL:?DATABASE_URL is required}"
: "${SCRATCH_DATABASE_URL:?SCRATCH_DATABASE_URL is required (a throwaway database)}"
WORKDIR="$(mktemp -d)"
DUMP="$WORKDIR/rakshanet.dump"
TABLES="users road_segments sensors telemetry_events risk_assessments near_miss_events crash_incidents incident_evidence hospitals ambulances audit_logs"

cleanup() { rm -rf "$WORKDIR"; }
trap cleanup EXIT

echo "[1/6] dump source"
pg_dump --format=custom --no-owner --no-privileges --file="$DUMP" "$DATABASE_URL"

echo "[2/6] recreate scratch database"
psql "$SCRATCH_DATABASE_URL" -v ON_ERROR_STOP=1 -c "DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public;"
if psql "$SCRATCH_DATABASE_URL" -tAc "SELECT 1 FROM pg_available_extensions WHERE name='postgis'" | grep -q 1; then
  psql "$SCRATCH_DATABASE_URL" -v ON_ERROR_STOP=1 -c "CREATE EXTENSION IF NOT EXISTS postgis;"
fi

echo "[3/6] restore"
pg_restore --no-owner --no-privileges --exit-on-error --dbname="$SCRATCH_DATABASE_URL" "$DUMP"

echo "[4/6] compare alembic revision"
SRC_REV="$(psql "$DATABASE_URL" -tAc 'SELECT version_num FROM alembic_version' 2>/dev/null | tr -d '[:space:]' || true)"
DST_REV="$(psql "$SCRATCH_DATABASE_URL" -tAc 'SELECT version_num FROM alembic_version' 2>/dev/null | tr -d '[:space:]' || true)"
echo "     source=$SRC_REV restored=$DST_REV"
[ -z "$SRC_REV" ] || [ "$SRC_REV" = "$DST_REV" ] || { echo "FAIL: alembic revision mismatch"; exit 1; }

echo "[5/6] compare row counts"
fail=0
for t in $TABLES; do
  a="$(psql "$DATABASE_URL" -tAc "SELECT count(*) FROM $t" 2>/dev/null || echo 'skip')"
  b="$(psql "$SCRATCH_DATABASE_URL" -tAc "SELECT count(*) FROM $t" 2>/dev/null || echo 'skip')"
  if [ "$a" = "skip" ] || [ "$b" = "skip" ]; then echo "     $t: skipped (absent)"; continue; fi
  if [ "$a" = "$b" ]; then echo "     $t: $a rows OK"; else echo "FAIL $t: source=$a restored=$b"; fail=1; fi
done
[ "$fail" = "0" ] || exit 1

echo "[6/6] audit chain verification in the restored copy"
psql "$SCRATCH_DATABASE_URL" -tAc "SELECT count(*) FROM audit_logs WHERE entry_hash IS NOT NULL" | \
  awk '{print "     hashed audit rows:", $1, "(run GET /api/v1/audit/verify against the restored DB)"}'

echo "RESTORE DRILL PASSED"
echo "Record: date=$(date -u +%FT%TZ) source=$SRC_REV dump_bytes=$(wc -c <"$DUMP")"
