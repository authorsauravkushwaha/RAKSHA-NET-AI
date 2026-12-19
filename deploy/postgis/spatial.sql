-- Optional PostGIS upgrade for RAKSHA-NET (audit item 86).
--
-- The portable schema stores coordinates as lat/lng FLOAT columns so the app
-- runs on SQLite for tests and on plain PostgreSQL. This script adds real
-- geometry + GiST indexes for deployments that need spatial queries at scale.
-- It is idempotent and runs OUTSIDE Alembic because GEOMETRY types require the
-- PostGIS extension, which SQLite cannot provide.
--
--   psql "$DATABASE_URL" -f deploy/postgis/spatial.sql
--
-- After running it, prefer bbox/GiST queries for corridor and radius search
-- instead of computing haversine in Python.

CREATE EXTENSION IF NOT EXISTS postgis;

-- Road segments as LineString
ALTER TABLE road_segments ADD COLUMN IF NOT EXISTS geom geometry(LineString, 4326);
UPDATE road_segments
   SET geom = ST_SetSRID(
         ST_MakeLine(
           ST_MakePoint(start_lng, start_lat),
           ST_MakePoint(end_lng, end_lat)
         ), 4326)
 WHERE geom IS NULL;
CREATE INDEX IF NOT EXISTS ix_road_segments_geom ON road_segments USING GIST (geom);

-- Telemetry points (nullable: some events are segment-level only)
ALTER TABLE telemetry_events ADD COLUMN IF NOT EXISTS geom geometry(Point, 4326);
UPDATE telemetry_events
   SET geom = ST_SetSRID(ST_MakePoint(lng, lat), 4326)
 WHERE geom IS NULL AND lat IS NOT NULL AND lng IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_telemetry_events_geom ON telemetry_events USING GIST (geom);

-- Near-miss and incident points
ALTER TABLE near_miss_events ADD COLUMN IF NOT EXISTS geom geometry(Point, 4326);
UPDATE near_miss_events
   SET geom = ST_SetSRID(ST_MakePoint(lng, lat), 4326)
 WHERE geom IS NULL;
CREATE INDEX IF NOT EXISTS ix_near_miss_events_geom ON near_miss_events USING GIST (geom);

ALTER TABLE crash_incidents ADD COLUMN IF NOT EXISTS geom geometry(Point, 4326);
UPDATE crash_incidents
   SET geom = ST_SetSRID(ST_MakePoint(lng, lat), 4326)
 WHERE geom IS NULL;
CREATE INDEX IF NOT EXISTS ix_crash_incidents_geom ON crash_incidents USING GIST (geom);

-- Example: incidents within 2 km of a point, ordered by distance
-- SELECT id, ST_Distance(geom::geography, ST_MakePoint(87.32, 22.33)::geography) AS m
--   FROM crash_incidents
--  WHERE ST_DWithin(geom::geography, ST_MakePoint(87.32, 22.33)::geography, 2000)
--  ORDER BY m;
