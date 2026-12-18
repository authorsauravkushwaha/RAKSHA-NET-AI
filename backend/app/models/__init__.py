"""
RAKSHA-NET AI — ORM models.

All primary keys are UUIDs (string). All timestamps are UTC.
Records that are demonstration data carry `is_demo=True` (or source='simulation')
and must never be presented as real-world observations.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (Boolean, Column, DateTime, Float, ForeignKey, Integer,
                        String, Text, UniqueConstraint)
from sqlalchemy.orm import relationship

from app.core.database import Base


def uuid_str() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Role(Base):
    __tablename__ = "roles"
    id = Column(Integer, primary_key=True)
    name = Column(String(64), unique=True, nullable=False)
    description = Column(String(255), default="")


class User(Base):
    __tablename__ = "users"
    id = Column(String(36), primary_key=True, default=uuid_str)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(255), nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=False)
    phone = Column(String(32), default="")
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    last_login = Column(DateTime(timezone=True), nullable=True)
    role = relationship("Role")


class RoadSegment(Base):
    __tablename__ = "road_segments"
    id = Column(String(36), primary_key=True, default=uuid_str)
    code = Column(String(64), unique=True, nullable=False)
    name = Column(String(255), nullable=False)
    highway = Column(String(64), default="")
    country = Column(String(8), default="IN")
    road_class = Column(String(64), default="national_highway")
    direction = Column(String(16), default="both")
    start_lat = Column(Float, nullable=False)
    start_lng = Column(Float, nullable=False)
    end_lat = Column(Float, nullable=False)
    end_lng = Column(Float, nullable=False)
    length_km = Column(Float, default=1.0)
    curvature = Column(String(16), default="gentle")   # none|gentle|moderate|sharp
    gradient_percent = Column(Float, default=0.0)
    lanes = Column(Integer, default=2)
    speed_limit_kmh = Column(Integer, default=80)
    lit = Column(Boolean, default=False)
    accident_prone = Column(Boolean, default=False)
    is_demo = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class Vehicle(Base):
    __tablename__ = "vehicles"
    id = Column(String(36), primary_key=True, default=uuid_str)
    temp_track_id = Column(String(64), unique=True, nullable=False)  # temporary tracking id, NOT a plate number
    vehicle_type = Column(String(32), default="car")                 # car|truck|bus|motorcycle|auto|unknown
    first_seen = Column(DateTime(timezone=True), default=utcnow)
    last_seen = Column(DateTime(timezone=True), default=utcnow)


class Sensor(Base):
    __tablename__ = "sensors"
    id = Column(String(36), primary_key=True, default=uuid_str)
    code = Column(String(64), unique=True, nullable=False)
    name = Column(String(255), nullable=False)
    sensor_type = Column(String(32), nullable=False)  # camera|radar|environment|gps|gateway
    road_segment_id = Column(String(36), ForeignKey("road_segments.id"), nullable=True)
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    status = Column(String(16), default="online")     # online|degraded|offline
    firmware = Column(String(32), default="1.0.0")
    is_simulated = Column(Boolean, default=True)
    last_heartbeat = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    road_segment = relationship("RoadSegment")


class SensorHeartbeat(Base):
    __tablename__ = "sensor_heartbeats"
    id = Column(String(36), primary_key=True, default=uuid_str)
    sensor_id = Column(String(36), ForeignKey("sensors.id"), nullable=False, index=True)
    status = Column(String(16), nullable=False)
    metrics = Column(Text, default="{}")              # JSON
    created_at = Column(DateTime(timezone=True), default=utcnow, index=True)


class TelemetryEvent(Base):
    __tablename__ = "telemetry_events"
    id = Column(String(36), primary_key=True, default=uuid_str)
    sensor_id = Column(String(36), ForeignKey("sensors.id"), nullable=True)
    road_segment_id = Column(String(36), ForeignKey("road_segments.id"), nullable=True, index=True)
    vehicle_track_id = Column(String(64), nullable=True)
    vehicle_type = Column(String(32), default="unknown")
    speed_kmh = Column(Float, nullable=True)
    heading_deg = Column(Float, nullable=True)
    lat = Column(Float, nullable=True)
    lng = Column(Float, nullable=True)
    event_type = Column(String(32), default="vehicle")  # vehicle|speeding|braking|obstacle|weather|impact
    raw_source = Column(String(24), default="simulated")  # real|simulated|uploaded|estimated
    # Producer timestamp (sensor clock / field instrument). created_at is server arrival time;
    # they differ for store-and-forward replays and for CSV field ingests.
    observed_at = Column(DateTime(timezone=True), nullable=True)
    meta = Column(Text, default="{}")  # JSON: measurement method, calibration_ref, replayed, ...
    created_at = Column(DateTime(timezone=True), default=utcnow, index=True)


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"
    id = Column(String(36), primary_key=True, default=uuid_str)
    road_segment_id = Column(String(36), ForeignKey("road_segments.id"), nullable=True, index=True)
    risk_score = Column(Integer, nullable=False)
    category = Column(String(16), nullable=False)      # low|moderate|high|critical
    factors = Column(Text, default="[]")               # JSON list of contributing factors
    advisory_speed_kmh = Column(Integer, nullable=False)
    confidence = Column(Float, default=0.7)            # 0..1
    data_source = Column(String(24), default="simulated")
    created_at = Column(DateTime(timezone=True), default=utcnow, index=True)
    road_segment = relationship("RoadSegment")


class NearMissEvent(Base):
    __tablename__ = "near_miss_events"
    id = Column(String(36), primary_key=True, default=uuid_str)
    road_segment_id = Column(String(36), ForeignKey("road_segments.id"), nullable=True, index=True)
    event_type = Column(String(32), nullable=False)    # ttc|pet|sudden_braking|close_following|dangerous_overtake
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    vehicle_a = Column(String(64), nullable=True)
    vehicle_b = Column(String(64), nullable=True)
    relative_speed_kmh = Column(Float, nullable=True)
    ttc_seconds = Column(Float, nullable=True)
    pet_seconds = Column(Float, nullable=True)
    severity = Column(String(16), default="moderate")  # low|moderate|high|severe
    confidence = Column(Float, default=0.6)
    sensor_source = Column(String(24), default="simulated")
    verification_status = Column(String(16), default="unverified")  # unverified|verified|rejected
    created_at = Column(DateTime(timezone=True), default=utcnow, index=True)
    road_segment = relationship("RoadSegment")


class RiskHotspot(Base):
    __tablename__ = "risk_hotspots"
    id = Column(String(36), primary_key=True, default=uuid_str)
    road_segment_id = Column(String(36), ForeignKey("road_segments.id"), nullable=True, index=True)
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    near_miss_count = Column(Integer, default=0)
    severity_weight = Column(Float, default=0)
    dominant_event_type = Column(String(32), default="")
    last_event_at = Column(DateTime(timezone=True), nullable=True)
    recommendation = Column(Text, default="")
    updated_at = Column(DateTime(timezone=True), default=utcnow)


class CrashIncident(Base):
    __tablename__ = "crash_incidents"
    id = Column(String(36), primary_key=True, default=uuid_str)
    road_segment_id = Column(String(36), ForeignKey("road_segments.id"), nullable=True)
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    state = Column(String(24), default="SUSPECTED", index=True)
    # NORMAL, SUSPECTED, CORROBORATING, VERIFIED, DISPATCH_PENDING,
    # ACKNOWLEDGED, RESPONDING, RESOLVED, FALSE_ALARM
    severity = Column(String(16), default="unknown")   # unknown|minor|moderate|major (evidence-bounded)
    vehicles_involved = Column(Integer, nullable=True) # only when supported by evidence
    possible_blockage = Column(Boolean, nullable=True)
    detection_confidence = Column(Float, default=0.0)
    source = Column(String(24), default="simulated")   # manual|telemetry|camera|radar|simulated
    description = Column(Text, default="")
    rejected_reason = Column(Text, default="")
    reported_by = Column(String(36), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow)
    acknowledged_at = Column(DateTime(timezone=True), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    road_segment = relationship("RoadSegment")
    evidence = relationship("IncidentEvidence", back_populates="incident", cascade="all, delete-orphan")


class IncidentEvidence(Base):
    __tablename__ = "incident_evidence"
    id = Column(String(36), primary_key=True, default=uuid_str)
    incident_id = Column(String(36), ForeignKey("crash_incidents.id"), nullable=False, index=True)
    signal_type = Column(String(32), nullable=False)   # deceleration|impact|camera|radar|manual|countdown
    payload = Column(Text, default="{}")               # JSON
    confidence = Column(Float, default=0.5)
    source = Column(String(24), default="simulated")
    created_at = Column(DateTime(timezone=True), default=utcnow)
    incident = relationship("CrashIncident", back_populates="evidence")


class Ambulance(Base):
    __tablename__ = "ambulances"
    id = Column(String(36), primary_key=True, default=uuid_str)
    code = Column(String(32), unique=True, nullable=False)
    vehicle_type = Column(String(32), default="basic")  # basic|advanced|patient_transport
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    availability = Column(String(16), default="available")  # available|assigned|offline
    capabilities = Column(Text, default="[]")               # JSON list e.g. ["bls","oxygen"]
    is_simulated = Column(Boolean, default=True)
    last_location_update = Column(DateTime(timezone=True), default=utcnow)
    assigned_incident_id = Column(String(36), nullable=True)
    response_status = Column(String(24), default="idle")    # idle|dispatched|en_route|arrived|returning


class AmbulanceLocation(Base):
    __tablename__ = "ambulance_locations"
    id = Column(String(36), primary_key=True, default=uuid_str)
    ambulance_id = Column(String(36), ForeignKey("ambulances.id"), nullable=False, index=True)
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, index=True)


class Hospital(Base):
    __tablename__ = "hospitals"
    id = Column(String(36), primary_key=True, default=uuid_str)
    name = Column(String(255), nullable=False)
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    address = Column(String(255), default="")
    ed_available = Column(Boolean, default=True)
    trauma_capability = Column(String(8), default="II")     # I|II|III|none
    contact = Column(String(64), default="")                # demo contact, never dialed by software
    is_simulated = Column(Boolean, default=True)
    last_availability_update = Column(DateTime(timezone=True), default=utcnow)
    capabilities = relationship("HospitalCapability", back_populates="hospital", cascade="all, delete-orphan")


class HospitalCapability(Base):
    __tablename__ = "hospital_capabilities"
    id = Column(String(36), primary_key=True, default=uuid_str)
    hospital_id = Column(String(36), ForeignKey("hospitals.id"), nullable=False, index=True)
    capability = Column(String(64), nullable=False)         # e.g. "ct_scan", "ventilator", "blood_bank"
    available = Column(Boolean, default=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow)
    hospital = relationship("Hospital", back_populates="capabilities")


class EmergencyAssignment(Base):
    __tablename__ = "emergency_assignments"
    id = Column(String(36), primary_key=True, default=uuid_str)
    incident_id = Column(String(36), ForeignKey("crash_incidents.id"), nullable=False, index=True)
    ambulance_id = Column(String(36), ForeignKey("ambulances.id"), nullable=True)
    recommended_hospital_id = Column(String(36), ForeignKey("hospitals.id"), nullable=True)
    assigned_hospital_id = Column(String(36), ForeignKey("hospitals.id"), nullable=True)
    route = Column(Text, default="{}")                      # JSON route summary
    eta_minutes = Column(Float, nullable=True)
    distance_km = Column(Float, nullable=True)
    routing_provider = Column(String(32), default="fallback-haversine")
    route_live = Column(Boolean, default=False)
    status = Column(String(24), default="recommended")      # recommended|assigned|completed|cancelled
    recommended_by = Column(String(24), default="system")
    assigned_by = Column(String(36), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    acknowledged_at = Column(DateTime(timezone=True), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)


class RoutingRecord(Base):
    __tablename__ = "routing_records"
    id = Column(String(36), primary_key=True, default=uuid_str)
    origin_lat = Column(Float, nullable=False)
    origin_lng = Column(Float, nullable=False)
    dest_lat = Column(Float, nullable=False)
    dest_lng = Column(Float, nullable=False)
    provider = Column(String(32), nullable=False)
    live = Column(Boolean, default=False)
    distance_km = Column(Float, nullable=False)
    duration_min = Column(Float, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class Alert(Base):
    __tablename__ = "alerts"
    id = Column(String(36), primary_key=True, default=uuid_str)
    level = Column(String(16), nullable=False, default="info")   # info|caution|danger|critical
    title = Column(String(255), nullable=False)
    message = Column(Text, default="")
    audience = Column(String(24), default="authority")           # authority|driver|all
    road_segment_id = Column(String(36), ForeignKey("road_segments.id"), nullable=True)
    incident_id = Column(String(36), ForeignKey("crash_incidents.id"), nullable=True)
    acknowledged = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, index=True)


class NotificationHistory(Base):
    __tablename__ = "notification_history"
    id = Column(String(36), primary_key=True, default=uuid_str)
    alert_id = Column(String(36), ForeignKey("alerts.id"), nullable=True)
    channel = Column(String(24), default="in_app")               # in_app|signage|mqtt|websocket
    recipient = Column(String(128), default="")
    status = Column(String(16), default="delivered")             # delivered|queued|failed
    created_at = Column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(String(36), primary_key=True, default=uuid_str)
    user_id = Column(String(36), nullable=True, index=True)
    action = Column(String(64), nullable=False)
    entity = Column(String(64), default="")
    entity_id = Column(String(64), default="")
    details = Column(Text, default="{}")                          # JSON
    ip_address = Column(String(64), default="")
    created_at = Column(DateTime(timezone=True), default=utcnow, index=True)


class SimulationScenario(Base):
    __tablename__ = "simulation_scenarios"
    __table_args__ = (UniqueConstraint("name", name="uq_simulation_scenario_name"),)
    id = Column(String(36), primary_key=True, default=uuid_str)
    name = Column(String(64), nullable=False)
    description = Column(Text, default="")
    status = Column(String(16), default="idle")                  # idle|running|stopped
    speed = Column(Float, default=1.0)
    started_at = Column(DateTime(timezone=True), nullable=True)
    stopped_at = Column(DateTime(timezone=True), nullable=True)


class SystemHealth(Base):
    __tablename__ = "system_health"
    id = Column(String(36), primary_key=True, default=uuid_str)
    component = Column(String(64), unique=True, nullable=False)
    status = Column(String(16), default="healthy")               # healthy|degraded|down
    details = Column(Text, default="{}")
    checked_at = Column(DateTime(timezone=True), default=utcnow)
