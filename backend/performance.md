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
- Seed volume: small (KBs). Performance at 10⁶+ telemetry rows untested — add TimescaleDB or partitioning + retention job (privacy ≤72 h derived data).

## Known inefficiencies (accepted for demo)
- Analytics window filtering in Python rather than SQL (fine at demo volumes).
- near_misses window filter uses cast(Date) — index-friendlier expression documented in code.
- No Redis caching of overview/risk endpoints (adds 30-60 ms each) — `redis` client in compose for future use.

## If you ship this
1. Run `k6` against staging with realistic concurrency; record p95/p99 at 50/200/500 VU.
2. Switch to PostgreSQL; re-measure; add `EXPLAIN ANALYZE` for overview queries.
3. Route-split the frontend; target <300 kB initial JS.
