"""Operator-side enrollment. Never install an operator token onto a vehicle."""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "vehicle/sdk/python"))
from vehicle_sdk import HttpsTransport  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--code", required=True)
    parser.add_argument("--name", default="RAKSHA-NET onboard unit")
    parser.add_argument("--lat", type=float, default=22.3358)
    parser.add_argument("--lng", type=float, default=87.3239)
    parser.add_argument("--out", type=Path, default=ROOT / ".vehicle-provision")
    parser.add_argument("--real", action="store_true", help="register a non-simulated unit (estimated reports only)")
    args = parser.parse_args()
    token = os.getenv("RAKSHA_AUTH_TOKEN")
    api = os.getenv("RAKSHA_API", "http://127.0.0.1:8000/api/v1")
    if not token:
        parser.error("RAKSHA_AUTH_TOKEN is required on the enrollment workstation")
    if not re.fullmatch(r"[A-Za-z0-9-]{3,64}", args.code):
        parser.error("--code must be 3–64 letters, numbers or hyphens")
    if not (-90 <= args.lat <= 90 and -180 <= args.lng <= 180):
        parser.error("--lat/--lng must be valid coordinates")
    if args.real and urlsplit(api).scheme != "https":
        parser.error("Non-simulated enrollment requires HTTPS")
    try:
        transport = HttpsTransport(api, token)
    except ValueError as exc:
        parser.error(str(exc))
    subprocess.run([str(ROOT / "scripts/vehicle/bench-check.sh")], check=True)
    os.umask(0o077)
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    secret_path = args.out / f"{args.code}.secret"
    # Reserve a new file before modifying the registry; never overwrite credentials.
    try:
        with secret_path.open("x", encoding="utf-8") as output:
            try:
                status, data = transport._post("/sensors", {
                    "code": args.code, "name": args.name, "lat": args.lat, "lng": args.lng,
                    "sensor_type": "vehicle", "is_simulated": not args.real,
                })
                if status != 201:
                    raise RuntimeError(f"Registration failed (status {status}). Verify registry state before retrying.")
                sensor_id = data["sensor"]["id"]
                status, data = transport._post(f"/sensors/{sensor_id}/device-credential", {})
                if status != 201:
                    raise RuntimeError(f"Credential issuance failed (status {status}); review registered sensor {sensor_id}.")
                output.write(data["device_secret"] + "\n")
            except (RuntimeError, OSError, KeyError, TypeError):
                secret_path.unlink(missing_ok=True)
                raise
    except (RuntimeError, OSError, KeyError, TypeError) as exc:
        print(f"Enrollment failed: {exc}", file=sys.stderr)
        return 1
    print(f"Enrolled {args.code} (registry ID {sensor_id}). Credential written to {secret_path}.")
    print("Transfer only this credential using an approved secure channel. Configure RAKSHA_DEVICE_SECRET_FILE, RAKSHA_BACKEND and RAKSHA_SENSOR_CODE on the gateway.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
