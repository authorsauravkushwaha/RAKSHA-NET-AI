#!/usr/bin/env python3
"""Run the RAKSHA-NET one-site field pilot described in docs/pilot-protocol.md.

This is the executable form of the remaining pilot gap. The platform already
enforces provenance at the API boundary (raw_source=real needs a registered
non-simulated sensor + observed_at + calibration_ref); this tool *orchestrates*
the human procedure so it cannot be skipped:

  1. register the calibrated instrument as a real (is_simulated=false) sensor
  2. dry-run the day's CSV (the ingest script refuses plate-like ids / bad rows)
  3. send it -> rows land in the `real` ledger, attested to the operator's account
  4. confirm GET /analytics/provenance flips `field_data_present` to true
  5. emit a DESCRIPTIVE report only — the tool refuses to make any safety claim

Honesty rails enforced in code:
  * --assert-safety-claim is rejected outright (exit 2).
  * --ack-no-safety-claim is REQUIRED to produce a report; the report carries a
    "no crash/casualty-reduction claim" banner by construction.

Usage:
  python3 scripts/pilot/run_pilot.py \\
      --api https://control.example.org/api/v1 --token "$RAKSHA_TOKEN" \\
      --sensor-code RAD-PILOT-01 --sensor-name "Lidar WB-NH16 km112" \\
      --sensor-type radar --lat 22.3358 --lng 87.3239 \\
      --csv day1.csv --authority-ref "NHAI/PD/2026/0042" \\
      --calibration-ref CAL-2026-12-001 --site-code WB-NH16-KM112-113 \\
      --ack-no-safety-claim
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))


# ----------------------------------------------------------------- transport
class HttpApi:
    """urllib-backed API client. Swap in a TestClient adapter in unit tests."""

    def __init__(self, base: str, timeout: float = 20.0):
        self.base = base.rstrip("/")
        self.timeout = timeout

    def _req(self, method: str, path: str, token: str, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            self.base + path, data=data, method=method,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return r.status, _maybe_json(r.read().decode())
        except urllib.error.HTTPError as exc:
            return exc.code, _maybe_json(exc.read().decode())
        except urllib.error.URLError as exc:
            return 0, {"error": str(exc.reason)}

    def post(self, path, token, body=None):
        return self._req("POST", path, token, body)

    def get(self, path, token):
        return self._req("GET", path, token, None)


def _maybe_json(text: str):
    text = (text or "").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


# ----------------------------------------------------------------- steps
def register_sensor(api, token, code, name, sensor_type, lat, lng):
    """Register the calibrated instrument as a REAL sensor (idempotent)."""
    status, body = api.post("/sensors", token, {
        "code": code, "name": name, "sensor_type": sensor_type,
        "lat": float(lat), "lng": float(lng), "is_simulated": False,
    })
    if status in (200, 201):
        return True, body.get("sensor")
    if status == 409:  # already registered — fine
        return True, {"code": code, "note": "already registered"}
    return False, body


def _ingest_module():
    """Lazily import the CSV parser so --help works without it on the path."""
    sys.path.insert(0, HERE)
    import ingest_field_csv as mod  # noqa: F401
    return mod


def dry_run_csv(csv_path: str) -> tuple[bool, str]:
    """Validate the CSV with the ingest script's own checks (no network)."""
    inc = _ingest_module()
    errors = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        for i, row in enumerate(csv.DictReader(f), start=2):
            try:
                inc.parse_row(row, i)
            except inc.RowError as exc:
                errors.append(str(exc))
    if errors:
        return False, "REFUSED — " + "; ".join(errors[:10])
    return True, "CSV valid — all rows pass provenance checks."


def ingest_csv(api, token: str, csv_path: str) -> tuple[int, int]:
    """Send the validated CSV through the platform (audited to `token`).

    Reuses ingest_field_csv.parse_row so the same provenance checks that the
    standalone script applies are enforced here too. `api` is any object with
    post(path, token, body) -> (status, body); the CLI passes HttpApi, tests
    pass an in-process TestClient adapter.
    """
    inc = _ingest_module()
    sent = failed = 0
    with open(csv_path, newline="", encoding="utf-8") as f:
        for i, row in enumerate(csv.DictReader(f), start=2):
            try:
                body = inc.parse_row(row, i)
            except inc.RowError:
                failed += 1
                continue
            status, _ = api.post("/telemetry", token, body)
            if status in (200, 201):
                sent += 1
            else:
                failed += 1
    return sent, failed


def check_provenance(api, token) -> tuple[bool, dict]:
    status, body = api.get("/analytics/provenance", token)
    if status != 200 or not isinstance(body, dict):
        return False, {"error": body}
    present = bool(body.get("field_data_present"))
    return present, body


def build_report(args, sensor_ok, dry_ok, dry_msg, sent, failed, present, ledger) -> str:
    measured = (ledger.get("telemetry", {}) or {}).get("measured", 0)
    return f"""# RAKSHA-NET field pilot — site {args.site_code}

**Operator-attested instrument:** `{args.sensor_code}` ({args.sensor_type}) @ {args.lat},{args.lng}
**Authority permission ref:** {args.authority_ref}
**Calibration ref:** {args.calibration_ref}
**Generated by:** `scripts/pilot/run_pilot.py`

> ⚠️ **NO SAFETY-IMPACT CLAIM.** This pilot measures speeds/conditions on one
> segment. It does **not** establish crash or casualty reduction. That requires a
> before/after or controlled design over months–years with authority crash records
> and an ethics review (docs/pilot-protocol.md §5). This report is descriptive only.

## Steps executed
| Step | Result |
|---|---|
| Register real sensor `{args.sensor_code}` | {'OK' if sensor_ok else 'FAILED'} |
| Dry-run CSV validation | {'OK' if dry_ok else 'FAILED'} |
| Ingest rows | sent={sent} failed={failed} |
| Provenance ledger `field_data_present` | {'TRUE' if present else 'FALSE'} |

## Ledger (measured rows are real field data)
```
{json.dumps(ledger, indent=2)[:1500]}
```

Measured telemetry rows now in ledger: **{measured}**.

## What this enables next (not claims)
- Describe the observed speed distribution vs the posted limit on this segment.
- Compare RiskCast's deterministic score against observed rain/night conditions *as a description*.
- Measure end-to-end pipeline latency (sensor → dashboard).

## Blocked until further work
- Crash/casualty-reduction claim (needs months–years + ethics review).
- Near-miss validation (needs calibrated fixed-camera homography).
- ImpactGuard validation on real crashes (needs staged test or retrospective data).
"""
    if not dry_ok:
        return (f"# RAKSHA-NET field pilot — site {args.site_code}\n\n"
                "> ⚠️ NO SAFETY-IMPACT CLAIM.\n\n"
                f"DRY-RUN FAILED — nothing was sent:\n{dry_msg}")


# ----------------------------------------------------------------- CLI
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api", default=os.environ.get("RAKSHA_API", "http://localhost:8000/api/v1"))
    ap.add_argument("--token", default=os.environ.get("RAKSHA_TOKEN", ""))
    ap.add_argument("--sensor-code", required=True)
    ap.add_argument("--sensor-name", required=True)
    ap.add_argument("--sensor-type", default="radar", choices=["camera", "radar", "environment", "gps", "gateway"])
    ap.add_argument("--lat", required=True)
    ap.add_argument("--lng", required=True)
    ap.add_argument("--csv", required=True)
    ap.add_argument("--site-code", required=True)
    ap.add_argument("--authority-ref", required=True, help="road-owning authority permission letter reference")
    ap.add_argument("--calibration-ref", required=True, help="CAL-YYYY-MM-NNN id from pilot-protocol §3")
    ap.add_argument("--report-out", default="")
    ap.add_argument("--dry-run", action="store_true", help="validate + plan only; send nothing")
    # Honesty rails:
    ap.add_argument("--assert-safety-claim", action="store_true", help="FORBIDDEN — rejected by design")
    ap.add_argument("--ack-no-safety-claim", action="store_true",
                    help="REQUIRED: operator confirms this pilot makes no safety-impact claim")
    a = ap.parse_args()

    if a.assert_safety_claim:
        print("REFUSED: --assert-safety-claim is not permitted. A one-site pilot cannot claim "
              "crash/casualty reduction. See docs/pilot-protocol.md §5.", file=sys.stderr)
        return 2
    if not a.ack_no_safety_claim:
        print("REQUIRED: pass --ack-no-safety-claim to confirm this pilot makes no safety-impact "
              "claim (docs/pilot-protocol.md §5).", file=sys.stderr)
        return 2
    if not a.token and not a.dry_run:
        print("--token is required to send (role needs sensors:write). Use --dry-run to plan only.",
              file=sys.stderr)
        return 2
    if not os.path.exists(a.csv):
        print(f"CSV not found: {a.csv}", file=sys.stderr)
        return 2

    api = HttpApi(a.api)
    print(f"[1/4] registering real sensor {a.sensor_code} …")
    sensor_ok, sensor_body = register_sensor(api, a.token, a.sensor_code, a.sensor_name,
                                             a.sensor_type, a.lat, a.lng)
    print(f"      -> {'OK' if sensor_ok else 'FAILED'} {sensor_body}")

    print(f"[2/4] dry-run CSV validation {a.csv} …")
    dry_ok, dry_msg = dry_run_csv(a.csv)
    print(dry_msg)

    if a.dry_run:
        print("\n--dry-run: planned only, nothing sent. Re-run without --dry-run to send.")
        return 0 if (sensor_ok and dry_ok) else 1

    print(f"[3/4] ingesting {a.csv} …")
    sent, failed = ingest_csv(a.api, a.token, a.csv)
    print(f"      -> sent={sent} failed={failed}")

    print("[4/4] confirming provenance ledger …")
    present, ledger = check_provenance(api, a.token)
    print(f"      -> field_data_present={present}")

    report = build_report(a, sensor_ok, dry_ok, dry_msg, sent, failed, present, ledger)
    if a.report_out:
        with open(a.report_out, "w", encoding="utf-8") as f:
            f.write(report)
        print(f"report written to {a.report_out}")
    else:
        print("\n" + report)

    return 0 if (sensor_ok and dry_ok and failed == 0 and present) else 1


if __name__ == "__main__":
    sys.exit(main())
