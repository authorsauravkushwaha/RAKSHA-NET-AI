"""Signal sources — the adapter layer between a car's real I/O and the SDK.

The SDK never assumes a specific bus. An OEM ports RAKSHA-NET to a vehicle by
implementing `SignalSource.read()` against that platform's APIs (e.g. automobile
CAN via socketcan, Android Automotive CarPropertyManager, AGL GraphQL, or a raw
OBD-II dongle). The reference ships a `SimulatedSource` (kinematic model) and thin
`GpsImuSource` / `ObdCanSource` stubs that show exactly where the real adapter
plugs in.
"""
from __future__ import annotations

import abc
import math
import random
import time
from dataclasses import dataclass


@dataclass
class VehicleState:
    speed_kmh: float | None = None
    heading_deg: float | None = None
    lat: float | None = None
    lng: float | None = None
    accel_g: float | None = None          # longitudinal acceleration in g (braking negative)
    yaw_rate_dps: float | None = None     # degrees/sec
    event_type: str = "vehicle"
    observed_at: str | None = None        # ISO-8601 UTC; None => agent stamps


class SignalUnavailable(Exception):
    """Recoverable provider outage or unavailable observation."""


class SignalSource(abc.ABC):
    @abc.abstractmethod
    def read(self) -> VehicleState:
        ...

    def close(self) -> None:  # pragma: no cover - default no-op
        pass


class SimulatedSource(SignalSource):
    """Deterministic-ish kinematic model for demos, CI and shadow-mode trials.

    Drives a vehicle along a straight rural corridor with gentle speed variation
    and occasional braking/harsh events. Produces *simulated* provenance by
    default (set raw_source via the agent), never 'real'.
    """

    def __init__(self, base_lat: float = 22.3358, base_lng: float = 87.3239,
                 seed: int | None = None, speed_limit_kmh: int = 80):
        self.lat0 = base_lat
        self.lng0 = base_lng
        self.limit = speed_limit_kmh
        self.t = 0.0
        self.rng = random.Random(seed)
        self.speed = 60.0

    def read(self) -> VehicleState:
        self.t += 1.0
        # speed wanders; occasionally a braking or speeding episode
        self.speed += self.rng.uniform(-6, 6)
        self.speed = max(0.0, min(140.0, self.speed))
        accel = self.rng.uniform(-0.4, 0.2)
        event = "vehicle"
        if self.speed > self.limit + 5:
            event = "speeding"
        if accel < -0.3:
            event = "harsh_braking"
        lat = self.lat0 + (self.t * self.speed / 3600.0) / 111320.0
        lng = self.lng0 + (self.t * self.speed / 3600.0) / (111320.0 * math.cos(math.radians(self.lat0)))
        return VehicleState(
            speed_kmh=round(self.speed, 1),
            heading_deg=90.0,
            lat=round(lat, 6),
            lng=round(lng, 6),
            accel_g=round(accel, 3),
            event_type=event,
        )


class GpsImuSource(SignalSource):
    """Reads GNSS + IMU. Reference stub: plug your platform's location/IMU API here.

    GNSS-derived speed is only 'real' with a calibrated/RTK fix; otherwise the
    agent should label it `estimated`. The stub raises so misconfiguration fails
    loudly instead of emitting fake positions.
    """

    def __init__(self, adapter=None):
        self.adapter = adapter  # callable() -> VehicleState, supplied by OEM

    def read(self) -> VehicleState:
        if self.adapter is None:
            raise NotImplementedError(
                "GpsImuSource needs an OEM adapter (platform GNSS/IMU API). "
                "Provide adapter=callable returning VehicleState, or use signal_source=simulated."
            )
        return self.adapter()


class ObdCanSource(SignalSource):
    """Reads vehicle speed / throttle / brake from the CAN bus or OBD-II.

    OBD-II/CAN speed is vehicle-calibrated, so it is the recommended `real` source.
    Reference stub: wire this to socketcan / python-can / your vendor SDK.
    """

    def __init__(self, adapter=None):
        self.adapter = adapter

    def read(self) -> VehicleState:
        if self.adapter is None:
            raise NotImplementedError(
                "ObdCanSource needs an OEM adapter (CAN/OBD-II reader). "
                "Provide adapter=callable returning VehicleState, or use signal_source=simulated."
            )
        return self.adapter()
