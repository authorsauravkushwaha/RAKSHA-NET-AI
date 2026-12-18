# Field Pilot Protocol — turning RAKSHA-NET from simulation into measurement

**Why this document exists.** Everything the platform shows today is simulated and labelled
as such. No software change can turn simulated data into field evidence. This protocol is
the executable procedure for the *first* real measurements, and the platform now enforces
its rules at the API boundary so a pilot cannot accidentally mix the two.

## 1. What the platform enforces (already implemented, tested)

| Rule | Enforced by | Test |
|---|---|---|
| `raw_source=real` needs a registered sensor with `is_simulated=false` | `POST /api/v1/telemetry` → 422 | `test_real_telemetry_requires_provenance` |
| `real` needs a producer timestamp (`observed_at`, UTC, not in the future) | same | same |
| A measured `speed_kmh` needs `meta.method` + `meta.calibration_ref` | same | same |
| Every `real` row is audited to the user who attested it | `audit_logs.action = telemetry.ingest_real` | same |
| Measured vs simulated counts are never merged | `GET /api/v1/analytics/provenance` | `test_provenance_ledger_separates_measured_from_simulated` |
| CSV ingest refuses rows whose track id looks like a number plate | `scripts/pilot/ingest_field_csv.py` | manual (see §4) |

The contract checks *provenance fields*, not truth. An authorised user can still attest to
bad data — which is why the audit row names them, and why §3 requires a calibration record
that someone signs.

## 2. Minimum viable pilot (one site)

- **Site:** one rural highway segment already in `road_segments` (or add it via `POST /api/v1/roads`).
- **Instrument:** one commercially calibrated speed instrument (doppler radar gun or lidar with a
  current calibration certificate), *or* inductive loops owned by the road authority.
  The ESP32 node's HB100/RCWL radar gate is a presence sensor — it does **not** measure speed and must
  stay `speed_kmh = null`.
- **Duration:** ≥ 2 weekdays + 1 weekend day, daylight and night sessions.
- **Permissions:** written permission from the road-owning authority; no video retained; no plates recorded.
- **People:** 2 observers (one operates the instrument, one logs), 1 safety marshal.

## 3. Calibration record (`calibration_ref`)

Create one record per instrument per session, stored outside the platform (e.g. the authority's
document system) and referenced by id:

```
CAL-<YYYY>-<MM>-<NNN>
  instrument:        make / model / serial
  certificate:       issuing lab, certificate no., valid-until date
  site check:        two-vehicle run with GPS-logged speed; |Δ| must be ≤ 2 km/h or ≤ 3 %
  mounting:          cosine angle to lane (deg) — speed readings must be cosine-corrected by the instrument or in the CSV
  observer:          name + signature
```

Rows carrying a `calibration_ref` that has no matching record are to be deleted from the dataset
before any analysis. (The platform cannot verify the external record; the pilot lead can.)

## 4. Recording and ingest

1. Register the instrument once: `POST /api/v1/sensors` with `"is_simulated": false`.
2. Log each pass in the CSV format documented at the top of `scripts/pilot/ingest_field_csv.py`
   (anonymous `vehicle_track_id` such as `tok-0001`; never a plate).
3. Validate without sending: `python scripts/pilot/ingest_field_csv.py day1.csv --dry-run`
4. Send: `python scripts/pilot/ingest_field_csv.py day1.csv --api https://<host>/api/v1 --token "$TOKEN"`
   (token of an AUTHORITY or SYSTEM_ADMIN account — the ingest is audited to it).
5. Confirm on the ledger: `GET /api/v1/analytics/provenance` → `telemetry.by_source.real` grows;
   `field_data_present` becomes `true`.

## 5. What a pilot can and cannot conclude

Can:
- Describe the measured speed distribution on that segment versus the posted limit.
- Compare RiskCast's deterministic score against observed conditions (rain, night) *as a
  description*, and tune weights for that site.
- Measure the end-to-end latency of the platform's own pipeline (sensor → dashboard).

Cannot (and the UI will keep saying so):
- Claim crash or casualty reduction. That needs a before/after or controlled design over
  months to years with crash records from the authority, and an ethics review.
- Validate the near-miss detectors: TTC/PET need calibrated trajectories from a fixed camera
  with homography (ai-engine/computer_vision/detector.py refuses to estimate speed without it).
- Validate ImpactGuard on real crashes — only a staged crash-test or retrospective data can.

## 6. Ethics and privacy checklist (before day 1)

- [ ] DPIA drafted (docs/privacy.md); no personal data in the CSV by construction.
- [ ] Authority permission letter on file; local police informed of roadside presence.
- [ ] Observers briefed: no plates, no faces, no video — instrument readouts only.
- [ ] Retention: pilot CSVs deleted after ingest; database retention per `docs/privacy.md`.
