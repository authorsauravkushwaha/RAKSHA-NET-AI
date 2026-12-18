"""Validate firmware-emitted payloads against hardware/sensor-protocol.md rules."""
import json
import sys

REQ_TELEMETRY = {"msg_id", "node_id", "site_id", "uptime_s", "radar", "environment", "firmware", "raw_source"}
REQ_HEALTH = {"node_id", "status", "metrics", "firmware"}


def main(path: str) -> int:
    errors, count = [], 0
    for line in open(path, encoding="utf-8"):
        kind, _, payload = line.rstrip("\n").partition(" ")
        try:
            doc = json.loads(payload)
        except json.JSONDecodeError as exc:
            errors.append(f"{kind}: invalid JSON ({exc}): {payload[:80]}")
            continue
        count += 1
        if kind == "TELEMETRY":
            missing = REQ_TELEMETRY - doc.keys()
            if missing:
                errors.append(f"telemetry missing {sorted(missing)}")
            if "observed_at" not in doc and doc.get("clock_unsynced") is not True:
                errors.append("telemetry without observed_at must set clock_unsynced")
            env = doc["environment"]
            if "rain_mmph" in env:
                errors.append("rain_mmph emitted by firmware (must be gateway-calibrated)")
            if "rain_raw" in env and env.get("calibrated") is not False:
                errors.append("rain_raw without calibrated:false")
            if doc["raw_source"] != "real":
                errors.append("firmware must label raw_source=real")
            for k in ("temp_c", "humidity_pct", "lux"):
                v = env.get(k)
                if v is not None and not isinstance(v, (int, float)):
                    errors.append(f"{k} not numeric/null")
        elif kind == "HEALTH":
            missing = REQ_HEALTH - doc.keys()
            if missing:
                errors.append(f"health missing {sorted(missing)}")
            if doc["status"] not in ("online", "degraded", "offline"):
                errors.append(f"bad health status {doc['status']}")
    for e in errors:
        print("SCHEMA FAIL:", e)
    print(f"validated {count} payload(s), {len(errors)} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
