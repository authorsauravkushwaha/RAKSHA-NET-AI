# Automaker evaluation: from localhost to a controlled pilot

RAKSHA-NET is a telemetry and operator decision-support prototype. Start offline or on an isolated test network. It is not approved for road deployment, connected emergency response, or vehicle control.

## Reproduce the bench evaluation

1. Run `./scripts/setup.sh` and `./scripts/run-demo.sh`. Open `http://localhost:5173` and use the authority demo account from the README. Do not expose demo credentials or the dev server to a public network.
2. Open **Vehicle Pilot**. Confirm the API/database card reads **Reachable**. Open **Manage units** and register a new **simulated** unit of type `vehicle`. Return to Vehicle Pilot and confirm its registration label. The heartbeat at registration is not evidence the agent is transmitting.
3. Run `./scripts/vehicle/bench-check.sh` from the repository root. Expect `validated 3 payload(s), 0 error(s)`. The fixtures are synthetic, including those that exercise the `real` payload format. Never submit them as field telemetry.
4. In **Simulation Centre**, run a scenario and review the resulting simulated telemetry or incident workflow. Record the revision, test date, environment and results. Do not include credentials or identifying vehicle data in the record.

## Exit criteria before a controlled pilot

| Review | Evidence to obtain from the OEM and project team |
| --- | --- |
| Integration | Named owner, supported gateway and OS, approved read-only signal interface, measured CPU/memory and network impact. No write access to ECUs or actuation. See [porting guide](../vehicle/spec.md). |
| Telemetry | Payload conformance, authenticated ingestion, correct timestamps/provenance, calibration records, and tests for dropped, duplicated, or delayed messages. Registry status alone is not enough. |
| Security and privacy | Approved network isolation and credentials, review of agent enrollment and revocation, consent and retention rules; no raw VIN, plate, or other direct identifiers. See [privacy guide](privacy.md). |
| Operations | Tested disable/uninstall and rollback, named support contact, operator review of alerts and false positives, and a documented test plan with stop criteria. See [pilot protocol](pilot-protocol.md). |
| Sign-off | Obtain documented authorization from OEM safety, security, privacy and operations owners before any on-vehicle pilot. Product deployment and any applicable compliance work are separate decisions. |
