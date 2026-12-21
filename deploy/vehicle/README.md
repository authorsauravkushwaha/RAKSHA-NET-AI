# Linux gateway release template

**Not an approval to install on a road vehicle.** This unit file is a starting
point for an OEM-managed Linux gateway, not a universal installer. The service
has no vehicle bus access: the OEM adapter must read through an approved,
read-only service (for example, via a vendor IPC endpoint), not an actuator API.
Do not grant broad device privileges to make an incompatible adapter work.

1. Test the adapter and these systemd restrictions on the target bench image.
   Install `run_agent.py`, `vehicle_sdk/`, an OEM-reviewed adapter, and a pinned
   interpreter environment at `/opt/rakshanet-agent/` under root-owned paths.
   Create the unprivileged `rakshanet-agent` system account and group.
2. Enroll from an operator workstation as described in the [porting guide](../../vehicle/spec.md).
   Load **only the vehicle credential** into `/etc/rakshanet-agent/vehicle.secret`
   (root-owned, mode `0600`); the unit uses systemd credentials. Keep the `agent.env`
   file root-owned and set `RAKSHA_BACKEND` to the approved HTTPS `/api/v1` URL,
   `RAKSHA_SENSOR_CODE` to the registered unit, `RAKSHA_SIGNAL_SOURCE` to the
   actual adapter profile (`gps_imu` or `obd_can`), `RAKSHA_SIGNAL_ADAPTER` to
   `approved_module:create_source`, and `RAKSHA_METHOD` to its method. Never put
   `RAKSHA_TOKEN` in the service environment; leave privacy mode enabled.
3. After target approval, install the unit, run `systemctl daemon-reload`, and
   start `rakshanet-agent`. Verify the expected unit receives **estimated** events,
   no location is emitted, and loss of network, invalid credentials, wake/sleep
   and shutdown behave within measured budgets. CI tests do not replace this step.
4. Roll back by stopping and disabling the service, revoking its credential with
   `DELETE /api/v1/sensors/{sensor_id}/device-credential` as an authorized operator,
   and removing the package and credential via the OEM's package manager. An
   operator can rotate a credential using the issuance endpoint with `?rotate=true`.
   Verify the old credential can no longer post before restoring service.

## Release gates not satisfied by this repository alone

- Signed release artifacts and secure install/upgrade/rollback for the OEM's target image.
- Target hardware adapter approval, hardware-in-the-loop and failure-mode results,
  measured CPU/memory/power/network budgets, and fleet-load/interoperability tests.
- OEM security, safety, privacy and operations sign-off, and any applicable regulatory review.
- This SDK has a bounded **in-memory** queue. It loses unsent samples on restart or
  power loss; delivery is not exactly once. Validate whether those constraints are
  acceptable for the intended application before approving a deployment.

For an implemented read-only adapter and reproducible fault tests, see the
[reference gateway verification record](../../docs/oem-gateway-evidence.md).
