# Deploying RAKSHA-NET AI (production stack)

`deploy/docker-compose.prod.yml` runs the hardened stack. The backend **refuses to start**
as `ENVIRONMENT=production` unless every item below is satisfied (`Settings.production_problems()`;
the CI job "Backend on PostgreSQL 16 + Redis 7" proves the gate fires and that a compliant
config boots).

| Requirement | Why | Env |
|---|---|---|
| PostgreSQL via `DATABASE_URL` (SQLite refused) | Alembic is the schema authority; `create_all` is skipped in production | `POSTGRES_PASSWORD` |
| Redis reachable | sessions, OTP, rate limiting — the in-memory shim raises in production | `REDIS_PASSWORD` |
| Random `SECRET_KEY` ≥ 24 chars | JWT signing | `SECRET_KEY` |
| `https://` origins only | no plaintext dashboard | `PUBLIC_ORIGIN` |
| OTP provider ≠ `log` | codes must not be written to logs | `OTP_PROVIDER`, `OTP_*` |
| `SEED_DEMO_DATA=false` + bootstrap admin | no known-password demo accounts in production | `BOOTSTRAP_ADMIN_EMAIL/PASSWORD` |
| Rate limiting enabled | abuse protection on auth + telemetry ingest | `RATE_LIMIT_*` |

## Proof it boots
CI job **"Build and boot the production stack"** builds both images on every PR, starts
Postgres + Redis + backend + TLS edge with a self-signed certificate, and asserts: health through
HTTPS, HSTS/CSP/XFO headers, HTTP→HTTPS redirect, dashboard served, demo accounts absent,
bootstrap admin login, Alembic-owned schema, demo reset refused, WebSocket upgrade through nginx,
edge rate limiting. Job **"In-vehicle SDK"** builds and tests the Python, C, and TypeScript
reference SDKs and runs the cross-language conformance checker (`vehicle/conformance/check.py`);
job **"Vehicle telemetry JSON-Schema"** validates the language-agnostic contract.

## Steps

```bash
cp .env.example .env            # fill the variables above; generate SECRET_KEY: openssl rand -hex 32
# TLS: put fullchain.pem + privkey.pem into deploy/certs/  (Let's Encrypt, or your internal CA)
docker compose --env-file .env -f deploy/docker-compose.prod.yml up -d --build --wait
docker compose --env-file .env -f deploy/docker-compose.prod.yml logs -f backend   # "Bootstrap SYSTEM_ADMIN created" on first boot
```

Open `https://<host>/`, sign in with the bootstrap admin, **rotate its password**, create
AUTHORITY / DISPATCHER accounts under *User & Role Management*, then unset
`BOOTSTRAP_ADMIN_*` in `.env`.

### What the edge (nginx) does
TLS 1.2/1.3, HSTS preload, CSP (`script-src 'self'`, OSM tiles allowed for `img-src`),
`X-Frame-Options DENY`, per-IP request limits (`/api/v1/auth/` 1 r/s, `/api/` 20 r/s),
WebSocket upgrade for `/api/v1/ws/monitoring`, static dashboard with immutable asset caching.
The API sets the same security headers itself, so it is safe even if exposed directly.

### Self-hosted routing (OSRM)
```bash
deploy/osrm/prepare.sh path/to/region.osm.pbf      # one-off; extracts from download.geofabrik.de (ODbL)
OSRM_URL=http://osrm:5000 docker compose -f deploy/docker-compose.prod.yml --profile routing up -d
```
Without `OSRM_URL`, routes are labelled `fallback-haversine`, `live=false` in every API response
and in the dispatcher UI. Nothing pretends to be turn-by-turn.

### OTP delivery
| `OTP_PROVIDER` | Needs | Notes |
|---|---|---|
| `webhook` | `OTP_WEBHOOK_URL` (https), optional `OTP_API_KEY` bearer | generic: your SMS/email gateway receives `{to, channel, message, purpose, ttl_seconds}` |
| `msg91` | `OTP_API_KEY` (authkey), `OTP_TEMPLATE_ID` | India SMS |
| `twilio` | `OTP_API_KEY="SID:TOKEN"`, `OTP_SENDER_ID` | SMS |

If delivery fails the API answers `502 Could not deliver the one-time code` and discards the code —
it never claims "sent" when it was not.

### Backups
`postgres-data` is a named volume; take `pg_dump` snapshots and keep WAL archiving on for PITR.
Redis holds only ephemeral state (sessions, OTP, rate windows) — losing it logs users out, nothing more.

### Optional analytics stores
Mongo / Cassandra / Elasticsearch / Neo4j are **not** part of this stack. They remain available for
experimentation in the root `docker-compose.yml` under `--profile extended`; the application treats
each as disabled when its URL is empty.
