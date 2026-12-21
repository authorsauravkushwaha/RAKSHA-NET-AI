"""Configuration for the in-vehicle agent.

Values come from the environment or explicit overrides. Enrollment creates a
separate vehicle-scoped credential; a deployment can inject it via a credential
file. Operator bearer credentials are only for legacy compatibility.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class VehicleConfig:
    # Identity — sensor_code is the onboard-unit id registered in the backend as a
    # real (is_simulated=false) sensor of type 'vehicle'.
    sensor_code: str = "VEH-DEFAULT"
    vehicle_type: str = "car"
    # Stable, anonymous vehicle id (hashed/VIN-derived token). NOT the plate or VIN.
    vehicle_id: str = "veh-anon"

    # Backend connection
    backend_url: str = "http://localhost:8000/api/v1"
    token: str = field(default="", repr=False)
    device_secret: str = field(default="", repr=False)
    transport: str = "https"  # https | mqtt
    mqtt_host: str = "127.0.0.1"
    mqtt_port: int = 1883
    mqtt_topic_prefix: str = "rakshanet"

    # Measurement provenance (required for raw_source=real)
    method: str = "obd-can"
    calibration_ref: str = "CAL-UNSET"

    # Behaviour
    sample_rate_hz: float = 1.0
    signal_source: str = "simulated"  # simulated | gps_imu | obd_can | v2x
    # Speed-limit context for 'speeding' detection (the backend is the authority;
    # the agent only flags locally as a hint).
    speed_limit_kmh: int = 80
    # Privacy: drop identifiable fields even if the source provides them.
    privacy_mode: bool = True

    @classmethod
    def from_env(cls, **overrides: Any) -> "VehicleConfig":
        def env(name: str, default: Any) -> Any:
            v = os.environ.get(name)
            if v is None:
                return default
            if isinstance(default, bool):
                return v.lower() in ("1", "true", "yes")
            if isinstance(default, int):
                return int(v)
            if isinstance(default, float):
                return float(v)
            return v

        cfg = cls(
            sensor_code=env("RAKSHA_SENSOR_CODE", cls.sensor_code),
            vehicle_type=env("RAKSHA_VEHICLE_TYPE", cls.vehicle_type),
            vehicle_id=env("RAKSHA_VEHICLE_ID", cls.vehicle_id),
            backend_url=env("RAKSHA_BACKEND", cls.backend_url),
            token=env("RAKSHA_TOKEN", cls.token),
            device_secret=env("RAKSHA_DEVICE_SECRET", ""),
            transport=env("RAKSHA_TRANSPORT", cls.transport),
            mqtt_host=env("RAKSHA_MQTT_HOST", cls.mqtt_host),
            mqtt_port=env("RAKSHA_MQTT_PORT", cls.mqtt_port),
            method=env("RAKSHA_METHOD", cls.method),
            calibration_ref=env("RAKSHA_CALIBRATION_REF", cls.calibration_ref),
            sample_rate_hz=env("RAKSHA_SAMPLE_RATE_HZ", cls.sample_rate_hz),
            signal_source=env("RAKSHA_SIGNAL_SOURCE", cls.signal_source),
            speed_limit_kmh=env("RAKSHA_SPEED_LIMIT_KMH", cls.speed_limit_kmh),
            privacy_mode=env("RAKSHA_PRIVACY_MODE", cls.privacy_mode),
        )
        secret_file = os.getenv("RAKSHA_DEVICE_SECRET_FILE")
        if secret_file:
            if cfg.device_secret:
                raise ValueError("Configure the device credential via either file or environment, not both")
            cfg.device_secret = Path(secret_file).read_text(encoding="utf-8").strip()
            if not cfg.device_secret:
                raise ValueError("Device credential file is empty")
        for k, v in overrides.items():
            setattr(cfg, k, v)
        return cfg


def load_config(**overrides: Any) -> VehicleConfig:
    return VehicleConfig.from_env(**overrides)
