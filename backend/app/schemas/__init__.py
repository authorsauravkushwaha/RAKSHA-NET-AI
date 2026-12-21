from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

# ----------------------------------------------------------------- auth
class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=10, max_length=128)
    phone: str = ""

    @field_validator("password")
    @classmethod
    def _strength(cls, v: str) -> str:
        if not any(c.isupper() for c in v) or not any(c.islower() for c in v) or not any(c.isdigit() for c in v):
            raise ValueError("Password must contain upper, lower and digit characters")
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    # Optional: browsers present the httpOnly cookie instead.
    refresh_token: str = ""


def _otp_target(v: str) -> str:
    if len(v) > 40:
        raise ValueError("Enter a mobile number with its country code")
    v = re.sub(r"[ ()-]", "", v.strip())
    if re.fullmatch(r"[6-9][0-9]{9}", v):
        v = "+91" + v
    elif re.fullmatch(r"91[6-9][0-9]{9}", v):
        v = "+" + v
    if not re.fullmatch(r"\+[1-9][0-9]{7,14}", v):
        raise ValueError("Enter an Indian mobile number or an international number beginning with +")
    return v


class OtpRequestBody(BaseModel):
    target: str                                   # canonical international phone
    purpose: Literal["login"] = "login"

    _check = field_validator("target")(_otp_target)  # type: ignore[assignment]


class OtpVerifyBody(BaseModel):
    target: str
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    purpose: Literal["login"] = "login"

    _check = field_validator("target")(_otp_target)  # type: ignore[assignment]


# ----------------------------------------------------------------- roads / sensors
class RoadSegmentCreate(BaseModel):
    code: str = Field(min_length=3, max_length=64, pattern=r"^[A-Z0-9\-]+$")
    name: str = Field(min_length=3, max_length=255)
    highway: str = ""
    country: str = "IN"
    road_class: str = "rural_road"
    direction: str = "both"
    start_lat: float = Field(ge=-90, le=90)
    start_lng: float = Field(ge=-180, le=180)
    end_lat: float = Field(ge=-90, le=90)
    end_lng: float = Field(ge=-180, le=180)
    length_km: float = Field(gt=0, le=1000)
    curvature: Literal["none", "gentle", "moderate", "sharp"] = "gentle"
    gradient_percent: float = Field(ge=-45, le=45, default=0.0)
    lanes: int = Field(ge=1, le=12, default=2)
    speed_limit_kmh: int = Field(ge=10, le=250, default=80)
    lit: bool = False
    accident_prone: bool = False


class SensorCreate(BaseModel):
    code: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9\-]+$")
    name: str = Field(min_length=3, max_length=255)
    sensor_type: Literal["camera", "radar", "environment", "gps", "gateway", "vehicle"]
    road_segment_id: str | None = None
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    is_simulated: bool = True


class TelemetryIngest(BaseModel):
    sensor_code: str | None = None
    road_segment_id: str | None = None
    road_segment_code: str | None = Field(default=None, max_length=64)
    observed_at: datetime | None = None          # producer timestamp; required for raw_source=real
    meta: dict[str, Any] = Field(default_factory=dict)
    vehicle_track_id: str | None = Field(default=None, max_length=64)
    vehicle_type: str = Field(default="unknown", max_length=32)
    speed_kmh: float | None = Field(default=None, ge=0, le=350)
    heading_deg: float | None = Field(default=None, ge=0, le=360)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    event_type: Literal["vehicle", "speeding", "braking", "harsh_braking", "obstacle",
                        "weather", "impact", "near_miss", "hazard"] = "vehicle"
    raw_source: Literal["real", "simulated", "uploaded", "estimated"] = "simulated"


# ----------------------------------------------------------------- risk
class RiskEvaluateRequest(BaseModel):
    road_segment_id: str | None = None
    speed_kmh: float | None = Field(default=None, ge=0, le=350)
    speed_limit_kmh: int | None = Field(default=None, ge=10, le=250)
    curvature: Literal["none", "gentle", "moderate", "sharp"] | None = None
    visibility_m: float = Field(default=1000, ge=0, le=10000)
    rainfall_mmph: float = Field(default=0, ge=0, le=150)
    surface: Literal["dry", "wet", "waterlogged", "icy"] = "dry"
    traffic_density: Literal["low", "moderate", "heavy"] = "low"
    closing_speed_kmh: float | None = Field(default=None, ge=0, le=400)
    obstacle_distance_m: float | None = Field(default=None, ge=0, le=5000)
    sudden_braking: bool = False
    near_misses_30d: int = Field(default=0, ge=0)
    lit: bool = True
    is_night: bool = False
    gradient_percent: float = Field(default=0.0, ge=-45, le=45)
    confidence: float | None = Field(default=None, ge=0, le=1)
    data_source: Literal["real", "simulated", "uploaded", "estimated"] = "simulated"
    vehicle_class: Literal["car", "motorcycle", "truck", "bus", "auto", "unknown"] = "car"
    speed_uncertainty_kmh: float | None = Field(default=None, ge=0, le=50)
    sensor_count: int = Field(default=1, ge=1, le=200)


# ----------------------------------------------------------------- near-miss
class NearMissCreate(BaseModel):
    road_segment_id: str | None = None
    event_type: Literal["ttc", "pet", "sudden_braking", "close_following", "dangerous_overtake", "unspecified_conflict"]
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    vehicle_a: str | None = Field(default=None, max_length=64)
    vehicle_b: str | None = Field(default=None, max_length=64)
    relative_speed_kmh: float | None = Field(default=None, ge=0, le=400)
    ttc_seconds: float | None = Field(default=None, ge=0, le=120)
    pet_seconds: float | None = Field(default=None, ge=0, le=120)
    severity: Literal["low", "moderate", "high", "severe"] = "moderate"
    confidence: float = Field(default=0.6, ge=0, le=1)
    sensor_source: Literal["real", "simulated", "uploaded", "estimated"] = "simulated"
    device_id: str | None = Field(default=None, max_length=64)
    observed_at: datetime | None = None
    exposure_passes: int | None = Field(default=None, ge=0, le=10_000_000,
                                        description="Vehicle passes observed in the same window (for rate normalisation)")
    dedup_window_seconds: int = Field(default=30, ge=1, le=3600)


class NearMissComputeRequest(BaseModel):
    """Trajectory-based conflict computation. Metrics are returned only when reliable."""
    path: Literal["closing", "crossing"] = "closing"
    distance_m: float | None = Field(default=None, ge=0)
    closing_speed_kmh: float | None = Field(default=None, ge=0)
    conflict_point_lat: float | None = Field(default=None, ge=-90, le=90)
    conflict_point_lng: float | None = Field(default=None, ge=-180, le=180)
    vehicle_a_lat: float | None = Field(default=None, ge=-90, le=90)
    vehicle_a_lng: float | None = Field(default=None, ge=-180, le=180)
    vehicle_b_lat: float | None = Field(default=None, ge=-90, le=90)
    vehicle_b_lng: float | None = Field(default=None, ge=-180, le=180)
    vehicle_a_speed_kmh: float | None = Field(default=None, ge=0, le=350)
    vehicle_b_speed_kmh: float | None = Field(default=None, ge=0, le=350)
    vehicle_a_heading_deg: float | None = Field(default=None, ge=0, le=360)
    vehicle_b_heading_deg: float | None = Field(default=None, ge=0, le=360)
    relative_accel_mps2: float | None = Field(default=None, ge=-12, le=12)
    # PET needs observed passage times at the conflict point, not arrival estimates
    vehicle_a_passage_at: datetime | None = None
    vehicle_a_clear_at: datetime | None = None
    vehicle_b_passage_at: datetime | None = None
    vehicle_b_clear_at: datetime | None = None
    position_sigma_m: float = Field(default=3.0, ge=0, le=50)
    speed_sigma_kmh: float = Field(default=2.0, ge=0, le=30)
    time_sigma_s: float = Field(default=0.2, ge=0, le=5)


# ----------------------------------------------------------------- incidents
class IncidentCreate(BaseModel):
    road_segment_id: str | None = None
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    description: str = Field(min_length=3, max_length=2000)
    source: Literal["manual", "telemetry", "camera", "radar", "connected_vehicle", "simulated"] = "manual"
    signal_type: Literal["deceleration", "impact", "camera", "radar", "manual_report", "connected_vehicle"] | None = None
    signal_confidence: float = Field(default=0.5, ge=0, le=1)
    signal_device_id: str | None = Field(default=None, max_length=64,
                                         description="Physical device that produced the initial signal")
    signal_observed_at: datetime | None = None
    signal_signature: str | None = Field(default=None, max_length=128)
    vehicles_involved: int | None = Field(default=None, ge=1, le=100)
    possible_blockage: bool | None = None
    reported_casualties: int | None = Field(default=None, ge=0, le=500)


class IncidentStatusPatch(BaseModel):
    state: Literal["NORMAL", "SUSPECTED", "CORROBORATING", "VERIFIED", "DISPATCH_PENDING",
                   "ACKNOWLEDGED", "RESPONDING", "RESOLVED", "FALSE_ALARM"]


class VerifyRequest(BaseModel):
    operator_confirmed: bool = True
    note: str = Field(default="", max_length=500)


class EvidenceAddRequest(BaseModel):
    """Operator-recorded corroborating evidence (e.g. camera operator saw the crash,
    connected vehicle telemetry reported deceleration)."""
    signal_type: Literal["deceleration", "impact", "camera", "radar", "manual_report", "connected_vehicle"]
    confidence: float = Field(default=0.6, ge=0, le=1)
    details: dict[str, Any] = Field(default_factory=dict)
    source: Literal["real", "simulated", "uploaded", "estimated"] = "simulated"
    device_id: str | None = Field(default=None, max_length=64)
    observed_at: datetime | None = None
    signature: str | None = Field(default=None, max_length=128)


class RejectRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


# ----------------------------------------------------------------- emergency
class HospitalCreate(BaseModel):
    name: str = Field(min_length=3, max_length=255)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    address: str = ""
    ed_available: bool = True
    trauma_capability: Literal["I", "II", "III", "none"] = "II"
    contact: str = ""
    is_simulated: bool = True
    capabilities: list[str] = Field(default_factory=list)
    ed_beds_available: int | None = Field(default=None, ge=0, le=5000)
    ed_capacity: int | None = Field(default=None, ge=0, le=5000)
    diversion: bool = False
    availability_source: Literal["operator", "facility_feed", "demo_seed"] = "operator"


class AmbulanceCreate(BaseModel):
    code: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9\-]+$")
    vehicle_type: Literal["basic", "advanced", "patient_transport"] = "advanced"
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    capabilities: list[str] = Field(default_factory=list)
    is_simulated: bool = True


class AmbulanceLocationPatch(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class ClosureModel(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    radius_m: float = Field(default=300, ge=10, le=20000)
    reason: str = Field(default="", max_length=200)


class RecommendRequest(BaseModel):
    incident_id: str
    required_capabilities: list[str] = Field(default_factory=list)
    ambulance_capabilities: list[str] = Field(default_factory=list)
    max_eta_minutes: float = Field(default=120, gt=0, le=600)
    road_class: Literal["national_highway", "state_highway", "district_road",
                        "rural_road", "urban_arterial"] = "national_highway"
    congestion: Literal["free", "moderate", "heavy", "gridlock"] = "moderate"
    closures: list[ClosureModel] = Field(default_factory=list)
    alternates: int = Field(default=2, ge=0, le=4)


class AllocationRequest(BaseModel):
    incidents: list[dict[str, Any]] = Field(default_factory=list,
                                            description="[{incident_id, lat, lng, priority, casualties}]")
    required_capabilities: list[str] = Field(default_factory=list)


class AssignRequest(BaseModel):
    incident_id: str
    ambulance_id: str
    hospital_id: str | None = None     # dispatcher may override recommended hospital
    note: str = Field(default="", max_length=500)


# ----------------------------------------------------------------- simulation
class SimulationStartRequest(BaseModel):
    scenario: Literal["normal_highway", "overspeed", "rain_curve", "near_miss", "crash",
                      "emergency_routing", "network_failure", "false_alarm"]
    speed: float = Field(default=1.0, ge=0.25, le=8.0)


class ScenarioRequest(BaseModel):
    scenario: Literal["normal_highway", "overspeed", "rain_curve", "near_miss", "crash",
                      "emergency_routing", "network_failure", "false_alarm"]


# ----------------------------------------------------------------- alerts / users
class AlertAckRequest(BaseModel):
    acknowledged: bool = True


class UserCreateRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=255)
    role: Literal["SYSTEM_ADMIN", "AUTHORITY", "DISPATCHER", "PARAMEDIC", "DRIVER", "ANALYST"]
    password: str = Field(min_length=10, max_length=128)


class ConsentRequest(BaseModel):
    purpose: Literal["telemetry", "location", "emergency_contact", "analytics"]
    granted: bool
    policy_version: str = Field(default="2026-12", max_length=32)


class UserRolePatch(BaseModel):
    role: Literal["SYSTEM_ADMIN", "AUTHORITY", "DISPATCHER", "PARAMEDIC", "DRIVER", "ANALYST"]


class HealthProbe(BaseModel):
    component: str
    status: Literal["healthy", "degraded", "down"]
    details: dict[str, Any] = Field(default_factory=dict)
