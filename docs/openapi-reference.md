# OpenAPI Reference — RAKSHA-NET AI v1.0.0

**Generated from the live server** (`GET /api/v1/openapi.json`). 56 paths. Interactive docs: `/api/docs` (Swagger UI), `/api/redoc`.

## Authentication

Obtain a token: `POST /api/v1/auth/login` → `{access_token, refresh_token, token_type}`. Then send `Authorization: Bearer <token>` on every request.

## Endpoints

- `GET` `/` — Root
- `GET` `/api/v1/alerts` — List Alerts  _(tags: alerts)_
- `POST` `/api/v1/alerts/{alert_id}/ack` — Ack Alert  _(tags: alerts)_
- `GET, POST` `/api/v1/ambulances` — List Ambulances  _(tags: ambulances)_
- `PATCH` `/api/v1/ambulances/{ambulance_id}/location` — Update Location  _(tags: ambulances)_
- `GET` `/api/v1/analytics/incident-trends` — Incident Trends  _(tags: analytics)_
- `GET` `/api/v1/analytics/near-miss-trends` — Near Miss Trends  _(tags: analytics)_
- `GET` `/api/v1/analytics/overview` — Overview  _(tags: analytics)_
- `GET` `/api/v1/analytics/response-performance` — Response Performance  _(tags: analytics)_
- `GET` `/api/v1/analytics/road-risk` — Road Risk  _(tags: analytics)_
- `GET` `/api/v1/audit/logs` — Audit Logs  _(tags: admin)_
- `POST` `/api/v1/auth/login` — Login  _(tags: auth)_
- `POST` `/api/v1/auth/logout` — Logout  _(tags: auth)_
- `GET` `/api/v1/auth/me` — Me  _(tags: auth)_
- `POST` `/api/v1/auth/refresh` — Refresh  _(tags: auth)_
- `POST` `/api/v1/auth/register` — Register  _(tags: auth)_
- `POST` `/api/v1/emergency/assign` — Assign  _(tags: emergency)_
- `POST` `/api/v1/emergency/recommend` — Recommend  _(tags: emergency)_
- `POST` `/api/v1/emergency/{incident_id}/close` — Close Case  _(tags: emergency)_
- `GET` `/api/v1/emergency/{incident_id}/tracking` — Tracking  _(tags: emergency)_
- `GET` `/api/v1/health` — Health  _(tags: admin)_
- `GET, POST` `/api/v1/hospitals` — List Hospitals  _(tags: hospitals)_
- `POST, GET` `/api/v1/incidents` — List Incidents  _(tags: incidents)_
- `GET` `/api/v1/incidents/{incident_id}` — Get Incident  _(tags: incidents)_
- `POST` `/api/v1/incidents/{incident_id}/evidence` — Add Evidence  _(tags: incidents)_
- `POST` `/api/v1/incidents/{incident_id}/reject` — Reject Incident  _(tags: incidents)_
- `POST` `/api/v1/incidents/{incident_id}/secondary-hazard` — Secondary Hazard  _(tags: incidents)_
- `PATCH` `/api/v1/incidents/{incident_id}/status` — Patch Status  _(tags: incidents)_
- `POST` `/api/v1/incidents/{incident_id}/verify` — Verify Incident  _(tags: incidents)_
- `POST, GET` `/api/v1/near-misses` — List Near Misses  _(tags: near-misses)_
- `POST` `/api/v1/near-misses/compute` — Compute  _(tags: near-misses)_
- `GET` `/api/v1/near-misses/heatmap` — Heatmap  _(tags: near-misses)_
- `GET` `/api/v1/near-misses/{event_id}` — Get Near Miss  _(tags: near-misses)_
- `POST` `/api/v1/near-misses/{event_id}/verify` — Verify Near Miss  _(tags: near-misses)_
- `POST` `/api/v1/risk/evaluate` — Evaluate  _(tags: risk)_
- `GET` `/api/v1/risk/history` — Risk History  _(tags: risk)_
- `GET` `/api/v1/risk/hotspots` — Risk Hotspots  _(tags: risk)_
- `GET` `/api/v1/risk/segments` — Risk Segments  _(tags: risk)_
- `GET, POST` `/api/v1/roads` — List Roads  _(tags: roads)_
- `GET` `/api/v1/roads/{road_id}` — Get Road  _(tags: roads)_
- `GET` `/api/v1/roads/{road_id}/near-misses` — Road Near Misses  _(tags: roads)_
- `GET` `/api/v1/roads/{road_id}/risk` — Road Risk  _(tags: roads)_
- `GET, POST` `/api/v1/sensors` — List Sensors  _(tags: sensors)_
- `GET` `/api/v1/sensors/{sensor_id}` — Get Sensor  _(tags: sensors)_
- `GET` `/api/v1/settings/profile` — Settings Profile  _(tags: admin)_
- `POST` `/api/v1/simulation/reset` — Reset  _(tags: simulation)_
- `POST` `/api/v1/simulation/scenario` — Run Scenario  _(tags: simulation)_
- `POST` `/api/v1/simulation/start` — Start  _(tags: simulation)_
- `GET` `/api/v1/simulation/status` — Status  _(tags: simulation)_
- `POST` `/api/v1/simulation/stop` — Stop  _(tags: simulation)_
- `GET, POST` `/api/v1/system/health` — System Health  _(tags: admin)_
- `POST` `/api/v1/telemetry` — Ingest Telemetry  _(tags: sensors)_
- `GET` `/api/v1/telemetry/latest` — Latest Telemetry  _(tags: sensors)_
- `GET, POST` `/api/v1/users` — List Users  _(tags: users)_
- `PATCH` `/api/v1/users/{user_id}/deactivate` — Deactivate  _(tags: users)_
- `PATCH` `/api/v1/users/{user_id}/role` — Set Role  _(tags: users)_
