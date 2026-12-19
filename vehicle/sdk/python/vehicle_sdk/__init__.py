"""RakshaNet in-vehicle software SDK (Python reference implementation).

This is the portable edge of RAKSHA-NET when the platform is installed in a car:
the vehicle's onboard compute runs this agent, reads its own signals (GPS/IMU,
OBD-II/CAN bus, or V2X), and streams privacy-safe telemetry to the cloud backend.

The *contract* (vehicle/spec/vehicle-telemetry.schema.json) is language-agnostic.
This Python package is the reference; see vehicle/sdk/c and vehicle/sdk/typescript
for other references, and vehicle/spec.md for the OEM porting guide.

Honesty rails (kept from the roadside design):
  * raw_source=real needs observed_at + meta.method + meta.calibration_ref.
  * speed is only 'real' when measured by a calibrated source (OBD/CAN, GNSS-RTK).
    Uncalibrated estimates use raw_source=estimated.
  * No plate, VIN, face or identity ever leaves the device (vehicle_track_id is
    an anonymous per-trip token; vehicle_id is a hashed, non-reversible token).
"""
from .agent import VehicleAgent, OfflineQueue, backoff_ms
from .config import VehicleConfig, load_config
from .protocol import (
    VERSION,
    ALLOWED_EVENT_TYPES,
    ALLOWED_METHODS,
    build_vehicle_telemetry,
    validate_vehicle_telemetry,
    to_json,
)
from .signal_source import (
    SignalSource,
    SimulatedSource,
    GpsImuSource,
    ObdCanSource,
    VehicleState,
)
from .transport import Transport, HttpsTransport, MqttTransport

__all__ = [
    "VehicleAgent", "OfflineQueue", "backoff_ms", "VehicleConfig", "load_config",
    "VERSION", "ALLOWED_EVENT_TYPES", "ALLOWED_METHODS",
    "build_vehicle_telemetry", "validate_vehicle_telemetry", "to_json",
    "SignalSource", "SimulatedSource", "GpsImuSource", "ObdCanSource", "VehicleState",
    "Transport", "HttpsTransport", "MqttTransport",
]
