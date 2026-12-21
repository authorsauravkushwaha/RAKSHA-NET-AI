# Reference gateway verification record

**Scope:** Debian GNU/Linux 12 (bookworm), Linux x86-64, Python 3.11, systemd 252
available in the sandbox. Gateway model: generic virtual x86-64 reference host.
There was no physical gateway or vehicle. The signal publisher in the tests is a
synthetic fixture, not an OEM-approved interface or hardware adapter.

## Read-only interface available for OEM integration

`vehicle_sdk.snapshot:create_source` reads `/run/oem-signals/speed.json` (or the
absolute path in `RAKSHA_SIGNAL_SNAPSHOT`). Only the separate OEM signal publisher
may write to the directory. Publish by writing a temporary file in the same trusted
directory and atomically renaming it into place. Grant the agent read-only permissions;
do not place the snapshot in an agent-writable directory. The agent does not access
vehicle buses, issue commands to the publisher, or modify the snapshot.

Each regular file must be at most 1 KiB and contain only these fields:

```json
{"version":1,"observed_at":"2026-12-20T19:00:00Z","speed_kmh":42.0}
```

Use the **current producer UTC timestamp**, not the example timestamp. The adapter
rejects records over five seconds old, future timestamps, and duplicates or older
observations within the same agent process. Valid speed is 0–350 km/h. Do not include
identifiers, coordinates, or diagnostic fields. Configure `RAKSHA_SIGNAL_ADAPTER`
to the factory above and set `RAKSHA_SIGNAL_SOURCE` and `RAKSHA_METHOD` to the
actual, approved signal provider. Non-simulated scoped-device reports are **estimated**.

## Reproduce the reference results

Run `python -m pytest -q vehicle/sdk/python/tests` from the repository root after
installing pytest. The automated checks show:

| Condition | Observed behavior |
| --- | --- |
| Missing, partial, oversized, stale, future, malformed or unexpected data | No observation forwarded. The agent reports the source as degraded and does not manufacture a substitute. |
| Symlink or named pipe at the snapshot path | Rejected; no read from a substitute path or waiting on a pipe. |
| Duplicate, publisher stops, then publisher resumes | Duplicates and missing data skipped; the next fresh observation is accepted. |
| Network unavailable, then restored | Pending events retry in FIFO order subject to backoff and queue limits. |
| Abrupt worker termination (`SIGKILL`) followed by restart | The in-memory queue is empty after restart. **Unsent data is lost.** This does not test an electrical power cut. |

## Evidence still required for a release decision

| Owner | Evidence required | Status |
| --- | --- | --- |
| OEM platform owner | Physical gateway model/revision, OS image/build, supported signal API and approved read-only publisher configuration | Not supplied |
| Hardware validation | Power-cut and brownout cycles, cold starts, suspend/resume, clock recovery, CPU/memory/power budgets, network and fleet-load results on the target image | Not run |
| OEM safety/security/privacy/operations | Approved data-loss tolerance or a durable/reconciled queue if required, approved package and rollback, signed review and release authorization | Not approved |
