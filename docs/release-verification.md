# Release verification record — 2026-12-20

| Check | Result | Scope |
| --- | --- | --- |
| Backend suite | 130 passed | Real PostgreSQL 16.16 and Redis 6.2.14, isolated loopback services on Linux; optional analytics stores disabled. No production infrastructure or customer data used. |
| Database migrations | Passed | Fresh PostgreSQL upgrade, Alembic schema drift check, downgrade to base, upgrade to head. |
| Production-mode application smoke test | Passed | Fresh migrated PostgreSQL database and real Redis. Verified bootstrap staff login, secure HTTP-only refresh cookie, rejected demo credentials, OTP destination normalization, no OTP in the API response, rejected code reuse, and denied staff queue access to a driver. SMS webhook response was mocked. |
| Frontend | 19 passed | Lint, tests and build completed in the preceding local run. |
| Vehicle SDK | 27 passed | Reference Linux adapter and fault tests, including process loss; no physical gateway or power-cut rig. |

This does not attest handset SMS delivery, an OEM hardware installation, or a
production deployment with PostGIS and Redis 7. The CI workflow also defines a
PostGIS/PostgreSQL 16 + Redis 7 job for repeatable deployment-family coverage.

## Close the remaining external checks

1. Configure an approved sender through deployment secrets using the
   [SMS setup instructions](../deploy/README.md#enable-live-driver-sms-sign-in).
   Run one live test to a consenting recipient. Confirm handset receipt and sign-in,
   not merely provider acceptance. Do not retain the OTP or the recipient's number
   in this evidence record.
2. Run the [gateway validation checklist](oem-gateway-evidence.md) on the selected
   OEM image and physical hardware. Record electrical power-cut/recovery behavior,
   resource measurements, and OEM approval separately from the simulated results.
