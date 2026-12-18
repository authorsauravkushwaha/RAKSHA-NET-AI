#!/usr/bin/env bash
# Build a self-hosted OSRM routing graph from an OpenStreetMap extract.
# Usage: deploy/osrm/prepare.sh <path-to-extract.osm.pbf>
# Extracts: https://download.geofabrik.de/ (ODbL — attribution required, see docs/DATA_SOURCES).
# Output lands in deploy/osrm/data and is mounted read-only by the "osrm" compose service.
set -euo pipefail
PBF="${1:?Usage: $0 region.osm.pbf}"
DATA="$(cd "$(dirname "$0")" && pwd)/data"
mkdir -p "$DATA"
cp "$PBF" "$DATA/region.osm.pbf"
IMG=ghcr.io/project-osrm/osrm-backend:v5.27.1
docker run --rm -t -v "$DATA:/data" "$IMG" osrm-extract -p /opt/car.lua /data/region.osm.pbf
docker run --rm -t -v "$DATA:/data" "$IMG" osrm-partition /data/region.osrm
docker run --rm -t -v "$DATA:/data" "$IMG" osrm-customize /data/region.osrm
echo "OSRM graph ready in $DATA. Start the stack with: docker compose -f deploy/docker-compose.prod.yml --profile routing up -d"
