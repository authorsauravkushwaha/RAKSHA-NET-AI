# OpenAPI Reference — RAKSHA-NET AI v1.1.0

**Generated from the live server** (`GET /api/v1/openapi.json`). 62 paths. Interactive docs: `/api/docs` (Swagger UI), `/api/redoc`.

## Authentication

`POST /api/v1/auth/login` (password) or `POST /api/v1/auth/refresh` → `{access_token, refresh_token}`. 
Passwordless: `POST /api/v1/auth/otp/request` → `POST /api/v1/auth/otp/verify` (Redis-backed, single-use, ≤5 attempts). 
Session control: `POST /api/v1/auth/logout` (denylists current access token), `POST /api/v1/auth/logout-all` (revokes every refresh session). Send `x-refresh-token` to revoke a specific refresh token on logout.

## Endpoints

- `GET` `/` — Root
- `GET` `/api/v1/alerts` — List Alerts
- `POST` `/api/v1/alerts/{alert_id}/ack` — Ack Alert
- `GET, POST` `/api/v1/ambulances` — List Ambulances
- `PATCH` `/api/v1/ambulances/{ambulance_id}/location` — Update Location
- `GET` `/api/v1/analytics/incident-trends` — Incident Trends
- `GET` `/api/v1/analytics/near-miss-trends` — Near Miss Trends
- `GET` `/api/v1/analytics/overview` — Overview
- `GET` `/api/v1/analytics/response-performance` — Response Performance
- `GET` `/api/v1/analytics/road-risk` — Road Risk
- `GET` `/api/v1/audit/logs` — Audit Logs
- `POST` `/api/v1/auth/login` — Login
- `POST` `/api/v1/auth/logout` — Logout
- `POST` `/api/v1/auth/logout-all` — Logout All
- `GET` `/api/v1/auth/me` — Me
- `POST` `/api/v1/auth/otp/request` — Otp Request
- `POST` `/api/v1/auth/otp/verify` — Otp Verify
- `POST` `/api/v1/auth/refresh` — Refresh
- `POST` `/api/v1/auth/register` — Register
- `POST` `/api/v1/emergency/assign` — Assign
- `POST` `/api/v1/emergency/recommend` — Recommend
- `POST` `/api/v1/emergency/{incident_id}/close` — Close Case
- `GET` `/api/v1/emergency/{incident_id}/tracking` — Tracking
- `GET` `/api/v1/evidence/status/mongo` — Mongo Status
- `GET` `/api/v1/evidence/{incident_id}` — List Blobs
- `GET` `/api/v1/health` — Health
- `GET, POST` `/api/v1/hospitals` — List Hospitals
- `POST, GET` `/api/v1/incidents` — List Incidents
- `GET` `/api/v1/incidents/{incident_id}` — Get Incident
- `POST` `/api/v1/incidents/{incident_id}/evidence` — Add Evidence
- `POST` `/api/v1/incidents/{incident_id}/reject` — Reject Incident
- `POST` `/api/v1/incidents/{incident_id}/secondary-hazard` — Secondary Hazard
- `PATCH` `/api/v1/incidents/{incident_id}/status` — Patch Status
- `POST` `/api/v1/incidents/{incident_id}/verify` — Verify Incident
- `POST, GET` `/api/v1/near-misses` — List Near Misses
- `POST` `/api/v1/near-misses/compute` — Compute
- `GET` `/api/v1/near-misses/heatmap` — Heatmap
- `GET` `/api/v1/near-misses/{event_id}` — Get Near Miss
- `POST` `/api/v1/near-misses/{event_id}/verify` — Verify Near Miss
- `POST` `/api/v1/risk/evaluate` — Evaluate
- `GET` `/api/v1/risk/history` — Risk History
- `GET` `/api/v1/risk/hotspots` — Risk Hotspots
- `GET` `/api/v1/risk/segments` — Risk Segments
- `GET, POST` `/api/v1/roads` — List Roads
- `GET` `/api/v1/roads/{road_id}` — Get Road
- `GET` `/api/v1/roads/{road_id}/near-misses` — Road Near Misses
- `GET` `/api/v1/roads/{road_id}/risk` — Road Risk
- `GET` `/api/v1/search` — Search
- `GET, POST` `/api/v1/sensors` — List Sensors
- `GET` `/api/v1/sensors/{sensor_id}` — Get Sensor
- `GET` `/api/v1/settings/profile` — Settings Profile
- `POST` `/api/v1/simulation/reset` — Reset
- `POST` `/api/v1/simulation/scenario` — Run Scenario
- `POST` `/api/v1/simulation/start` — Start
- `GET` `/api/v1/simulation/status` — Status
- `POST` `/api/v1/simulation/stop` — Stop
- `GET, POST` `/api/v1/system/health` — System Health
- `POST` `/api/v1/telemetry` — Ingest Telemetry
- `GET` `/api/v1/telemetry/latest` — Latest Telemetry
- `GET, POST` `/api/v1/users` — List Users
- `PATCH` `/api/v1/users/{user_id}/deactivate` — Deactivate
- `PATCH` `/api/v1/users/{user_id}/role` — Set Role
