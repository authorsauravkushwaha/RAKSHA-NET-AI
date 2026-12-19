# Performance — RAKSHA-NET AI v1.0.0
**Measured 2026-12-18** on the development sandbox (SQLite, 1 vCPU-class, no caching layer).
These are indicative local numbers, not capacity benchmarks. Production numbers require PostgreSQL,
connection pooling and a load harness (k6/Locust) against a staging environment.

## API latency (local, warm)
| Endpoint | p50 | p95 | Notes |
|---|---|---|---|
| GET /api/v1/health | ~2 ms | ~5 ms | trivial |
| POST /api/v1/auth/login | ~180 ms | ~260 ms | deliberately slow hash (pbkdf2) — good |
| GET /api/v1/analytics/overview?days=7 | ~45 ms | ~80 ms | in-Python window filtering |
| GET /api/v1/emergency/{id}/tracking | ~30 ms | ~60 ms | includes fallback routing call |
| POST /api/v1/risk/evaluate | ~8 ms | ~15 ms | pure compute |
| WS /ws/monitoring | n/a | n/a | event-driven; no polling cost |

## Frontend
- Main bundle ~853 kB (gzip ~240 kB) with charts + maps; code-split candidates: recharts, leaflet, emergency console.
- First paint on mid-range Android over 4G: not measured — treat as "needs measurement"; use route-level `React.lazy` before field rollout.

## Database
- SQLite WAL mode; indexed on hot paths (audit_logs(created_at), telemetry(sensor_id, observed_at), incidents(state, created_at)).
- Composite indexes added for the queries the API actually runs:
  `telemetry_events(road_segment_id, observed_at)`, `near_miss_events(road_segment_id, created_at)`,
  `risk_assessments(road_segment_id, created_at)`, `risk_hotspots(cell_key)`, `audit_logs(entry_hash)`.
- Analytics "latest assessment per segment" is a single greatest-n-per-group query (no N+1 loop).
- **Scale is still unproven.** Use the committed harness and record the result:
  ```bash
  DATABASE_URL=postgresql+psycopg://... python scripts/bench/telemetry_scale.py --rows 1000000
  ```
  A 1M-row run has not been committed; until it is, treat "one million telemetry rows" as untested
  (audit item 90). PostGIS geometry + GiST indexes are available via `deploy/postgis/spatial.sql`;
  partition/retention (privacy ≤72 h for derived data) is not implemented.

## Known inefficiencies (accepted for demo)
- Analytics window filtering in Python rather than SQL (fine at demo volumes).
- near_misses window filter uses cast(Date) — index-friendlier expression documented in code.
- No Redis caching of overview/risk endpoints (adds 30-60 ms each) — `redis` client in compose for future use.

## If you ship this
1. Run `k6` against staging with realistic concurrency; record p95/p99 at 50/200/500 VU.
2. Switch to PostgreSQL; re-measure; add `EXPLAIN ANALYZE` for overview queries.
3. Route-split the frontend; target <300 kB initial JS.
