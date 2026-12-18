# Safety Notes — RAKSHA-NET AI Field Hardware

## Electrical
- Fuse + TVS surge suppression on the 12 V input; discharge capacitors before servicing.
- Never power the node from vehicle 12 V without a dedicated automotive buck with load-dump protection.
- PoE preferred where available (802.3af, isolated). Conformal-coat PCBs in humid/coastal (e.g. coastal WB) deployments.
- Cable entry via IP68 glands; drip loops on every external cable.

## Mounting
- Poles clear of the clear zone; frangible posts or breakaway bases where roadside proximity standards apply (IRC:SP in India).
- Radar at 0.8–1.2 m mounting height, aligned with the carriageway, facing oncoming traffic, per radar datasheet. Avoid mounting where headlights blind the radar/camera.
- Signage/LCD faces drivers but must not impersonate or contradict official traffic signs (MUTCD/IRC:67). Mark prototypes "DEMONSTRATION".

## Weather & environment
- IP65 minimum enclosure; vented vs sealed trade-off documented; conformal coat recommended >80% RH sites.
- Operating range: verify −10 °C..+55 °C for all parts; condensation logic on power-up.

## Privacy
- Camera captures vehicles, not faces, by design: mount high, steep angle, frame the road.
- Raw video is NEVER stored on the gateway; only derived metadata (count, speed estimate, class) leaves the device. ANPR is explicitly out of scope for this prototype.
- If video is enabled for evaluation: on-device face/plate blur before any storage; retention ≤ 72 h; access audit-logged.

## Human factors & legal
- Audible/LED warnings are advisory. They do NOT replace statutory signage and must not reduce required sign spacing.
- Deployment on a public road requires NHAI/state PWD/police permission. This package is for closed pilots and proving grounds until authorized.
- No automated enforcement (fines) in this project. Speed readings are advisory decision support.
- Network security: unique credentials per device, broker ACLs, TLS, and fleet OTA signed images before any pilot.

## Testing discipline
Bench → closed track → shadow mode (record-only) on a live segment (with permission) → limited pilot.
Do NOT skip stages. Log every hardware assumption in `docs/testing.md`.
