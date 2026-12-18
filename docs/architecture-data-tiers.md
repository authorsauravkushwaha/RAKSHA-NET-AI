# Data Tier Architecture — Why Each Store, Where Each Is Wired
**Date:** 2026-12-18 · **Status:** implemented with explicit degraded modes; Docker compose provisions all seven services.

Honesty first: code paths are real and tested (fakeredis / mongomock in unit tests, live shim verified over HTTP).
No Cassandra/Neo4j/Elasticsearch server exists in this dev sandbox — those integrations are **config-gated no-ops / soft-fail** until pointed at a cluster, exactly as labelled below.

## Placement matrix
| Store | Role in RAKSHA-NET | Activation | Verified | Fallback when absent |
|---|---|---|---|---|
| **PostgreSQL** | System of record: users, RBAC, incidents, ambulances, hospitals, roads, assignments, audit | `DATABASE_URL` | ✅ tests + live | SQLite dev default |
| **Redis** | OTP challenges (hashed, TTL), refresh-session allowlist + access denylist, HTTP rate limit (fixed window), analytics cache-aside (15 s TTL), logout-all | `REDIS_URL` | ✅ fakeredis unit tests + **live HTTP verification** (login/OTP/logout-revoke/cache-hit) | dev: in-memory shim w/ loud warning · prod: hard fail |
| **MongoDB** | Flexible docs: evidence blobs (CV metadata, sensor dumps), event blobs, audit exports | `MONGO_URL` | ✅ mongomock unit tests | disabled → Postgres IncidentEvidence remains SoR; `/evidence/*` returns 503 w/ clear message |
| **Cassandra** | Append-only raw telemetry time-series, TTL 90 d, hourly buckets | `CASSANDRA_HOSTS` | ✅ guarded code path + disabled-path test | SQLite/Postgres `telemetry_events` only; soft-fail on error |
| **Elasticsearch** | Typo-tolerant global search over segments/hospitals/ambulances/sensors/incidents + did-you-mean | `ELASTICSEARCH_URL` | ✅ code path; integration gated on env | labelled `local-fuzzy` matcher (difflib) — related results + suggestion, never a bare "not found" |
| **Neo4j** | Relationship read model (segment↔sensor↔incident↔ambulance↔hospital) for multi-hop coverage queries | `NEO4J_URI` | ✅ cypher contracts unit-tested; sync hooks wired in dispatch path | no-op returns `False`; Postgres remains SoR; graph is rebuildable |

## Login-adjacent flows (all Redis)
1. `POST /auth/otp/request {target}` → 6-digit code, hashed (SHA-256 + salt), 300 s TTL, ≤5 attempts, 60 s cooldown, 5 req/h per target.
2. `POST /auth/otp/verify {target, code}` → single-use delete on success; new devices create DRIVER (least privilege), mirroring public registration.
3. `POST /auth/login` → issues jti-stamped access + refresh; refresh allowlist entry `sess:<user>:<jti>`.
4. `POST /auth/refresh` → **rotation**: presented refresh revoked, fresh pair issued. Replaying a rotated token → 401.
5. `POST /auth/logout` → access jti denylisted until exp; optional `x-refresh-token` header revokes that refresh.
6. `POST /auth/logout-all` → wildcard `sess:<user>:*` sweep.
7. Rate limit: `rl:http:<ip>:<window>` incr+expire → 429 over 240 req/min/IP.
8. Analytics overview: cache-aside `cache:analytics:overview:<days>` TTL 15 s; writers may `cache_invalidate('analytics:')`.

## Search contract
`GET /api/v1/search?q=<text>&limit=<n>` → `{query, provider, total, suggestion, results{group[]}, note}`.
A misspelled query **never dead-ends**: ES `fuzziness=AUTO` when configured, else local matcher returning
scored related hits (plus `suggestion` retry). Proven live: `q=Kharagpoor` → `WB-NH16-KM112-113` + `Kharagpur Sub-Divisional Hospital (DEMO)` (score 0.842).

## What is deliberately NOT in this tier
- No PII in Cassandra (TTL'd raw telemetry is corridor data). Evidence blobs avoid faces/plates by design constraint.
- Neo4j is derived, not authoritative — lose it and nothing transactional breaks.
- No Kafka/Pulsar yet: MQTT QoS1 + gateway WAL buffer satisfies the demo's offline story (Scenario 7). Add a broker when telemetry volume justifies it (> ~2k msg/s measured).
