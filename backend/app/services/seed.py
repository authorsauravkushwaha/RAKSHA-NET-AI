"""
Idempotent demo-data seeding. EVERYTHING here is demonstration data and is
labelled as such (is_demo=True / is_simulated=True / raw_source='simulated').
Coordinates: rural West Bengal, India (demo only — not real facilities).
Demo accounts are documented in README and must not be used in production.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import (Ambulance, CrashIncident, Hospital, HospitalCapability,
                        NearMissEvent, NotificationHistory, RiskAssessment, Role,
                        RoadSegment, Sensor, TelemetryEvent, User, Alert)

# (email, full_name, role, password, phone) — phones are demo-only pseudo-numbers used by the
# OTP flow; they never receive real SMS (delivery provider defaults to server-log in dev).
DEMO_ACCOUNTS = [
    ("admin@raksha-net.demo", "System Administrator", "SYSTEM_ADMIN", "Admin@Raksha123", "+919830000001"),
    ("authority@raksha-net.demo", "Highway Authority Officer", "AUTHORITY", "Authority@Raksha123", "+919830000002"),
    ("dispatcher@raksha-net.demo", "Emergency Dispatcher", "DISPATCHER", "Dispatch@Raksha123", "+919830000003"),
    ("paramedic@raksha-net.demo", "Paramedic Responder", "PARAMEDIC", "Paramedic@Raksha123", "+919830000004"),
    ("driver@raksha-net.demo", "Demo Driver", "DRIVER", "Driver@Raksha123", "+919830000005"),
    ("analyst@raksha-net.demo", "Safety Analyst", "ANALYST", "Analyst@Raksha123", "+919830000006"),
]

SEGMENTS = [
    # code, name, highway, cls, lat1,lng1, lat2,lng2, km, curvature, gradient, lanes, limit, lit, accident_prone
    ("WB-NH16-KM112-113", "NH-16 Kharagpur Bypass — sharp curve", "NH-16", "national_highway",
     22.3312, 87.3189, 22.3391, 87.3275, 1.4, "sharp", 2.5, 2, 80, False, True),
    ("WB-NH16-KM114-115", "NH-16 Medinipur approach — straight", "NH-16", "national_highway",
     22.3455, 87.3340, 22.3560, 87.3470, 1.6, "gentle", 0.5, 2, 80, True, False),
    ("WB-SH60-KM018-019", "SH-60 Bhagawanpur junction — crossroad", "SH-60", "state_highway",
     22.2970, 87.3890, 22.2880, 87.3965, 1.2, "moderate", 1.0, 2, 70, False, True),
    ("WB-R042-KM003-004", "Rural Road 42 Purba Medinipur — unlit stretch", "RR-42", "rural_road",
     22.4110, 87.4520, 22.4040, 87.4630, 1.3, "moderate", 4.0, 1, 40, False, False),
]

SENSORS = [
    ("GW-WB-001", "Roadside gateway — NH16 curve", "gateway", "WB-NH16-KM112-113", 22.3355, 87.3235),
    ("CAM-WB-001", "Camera — NH16 curve", "camera", "WB-NH16-KM112-113", 22.3352, 87.3231),
    ("RAD-WB-001", "Radar — NH16 curve", "radar", "WB-NH16-KM112-113", 22.3358, 87.3239),
    ("ENV-WB-001", "Environment station — NH16 curve", "environment", "WB-NH16-KM112-113", 22.3355, 87.3244),
    ("GW-WB-002", "Roadside gateway — SH60 junction", "gateway", "WB-SH60-KM018-019", 22.2926, 87.3928),
    ("CAM-WB-002", "Camera — SH60 junction", "camera", "WB-SH60-KM018-019", 22.2928, 87.3925),
    ("ENV-WB-002", "Environment station — SH60 junction", "environment", "WB-SH60-KM018-019", 22.2924, 87.3932),
    ("GW-WB-003", "Roadside gateway — Rural Rd 42", "gateway", "WB-R042-KM003-004", 22.4076, 87.4575),
    # In-vehicle software onboard units (the car is now an edge node). Simulated demo fleet.
    ("VEH-WB-001", "Demo car IVU — sedan", "vehicle", "WB-NH16-KM112-113", 22.3358, 87.3239),
    ("VEH-WB-002", "Demo car IVU — truck", "vehicle", "WB-NH16-KM112-113", 22.3361, 87.3242),
    ("VEH-WB-003", "Demo car IVU — bus", "vehicle", "WB-SH60-KM018-019", 22.2928, 87.3926),
]

AMBULANCES = [
    ("AMB-01", "advanced", 22.3420, 87.3310, ["als", "oxygen", "ventilator", "defibrillator"]),
    ("AMB-02", "basic",    22.3020, 87.3880, ["bls", "oxygen"]),
    ("AMB-03", "advanced", 22.4030, 87.4490, ["als", "oxygen", "ventilator", "ct_scan_support"]),
]

HOSPITALS = [
    ("Medinipur Medical College & Hospital (DEMO)", 22.4246, 87.4343, "Trauma Level I (simulated capability)", "I",
     True, ["ct_scan", "ventilator", "blood_bank", "operation_theatre", "neurosurgery"]),
    ("Kharagpur Sub-Divisional Hospital (DEMO)", 22.3301, 87.3225, "Trauma Level II (simulated capability)", "II",
     True, ["ct_scan", "ventilator", "blood_bank"]),
    ("Bhagawanpur Rural Health Centre (DEMO)", 22.2975, 87.3901, "Primary care only (simulated capability)", "III",
     True, ["first_aid"]),
    ("Contai District Hospital (DEMO)", 21.7815, 87.7531, "Trauma Level II (simulated capability)", "II",
     False, ["ct_scan", "oxygen"]),  # ED unavailable -> must be rejected by suitability engine
]

NOW = datetime.now(timezone.utc)


def seed_roles(db: Session) -> None:
    """Reference data required for the app to function at all (safe in production)."""
    for role_name in ("SYSTEM_ADMIN", "AUTHORITY", "DISPATCHER", "PARAMEDIC", "DRIVER", "ANALYST"):
        if not db.query(Role).filter_by(name=role_name).first():
            db.add(Role(name=role_name, description=f"{role_name.replace('_', ' ').title()} role"))
    db.commit()


def bootstrap_admin(db: Session, email: str, password: str) -> bool:
    """Create the first SYSTEM_ADMIN from BOOTSTRAP_ADMIN_EMAIL/PASSWORD when no admin exists.
    Returns True if created. Used for production where demo accounts are never seeded."""
    admin_role = db.query(Role).filter_by(name="SYSTEM_ADMIN").first()
    if db.query(User).filter_by(role_id=admin_role.id).first():
        return False
    if len(password) < 12:
        raise ValueError("BOOTSTRAP_ADMIN_PASSWORD must be at least 12 characters")
    db.add(User(email=email.lower(), full_name="System Administrator",
                hashed_password=hash_password(password), role_id=admin_role.id, is_active=True))
    db.commit()
    return True


def seed_roles_users(db: Session) -> None:
    seed_roles(db)
    for email, full_name, role_name, password, phone in DEMO_ACCOUNTS:
        existing = db.query(User).filter_by(email=email).first()
        if existing:
            if not existing.phone:  # backfill phones for OTP demo on older databases
                existing.phone = phone
            continue
        role = db.query(Role).filter_by(name=role_name).first()
        db.add(User(email=email, full_name=full_name, hashed_password=hash_password(password),
                    role_id=role.id, is_active=True, phone=phone))
    db.commit()


def seed_roads_sensors(db: Session) -> dict[str, RoadSegment]:
    seg_map = {}
    for code, name, hwy, cls, la1, ln1, la2, ln2, km, curv, grad, lanes, limit, lit, ap in SEGMENTS:
        seg = db.query(RoadSegment).filter_by(code=code).first()
        if not seg:
            seg = RoadSegment(code=code, name=name, highway=hwy, country="IN", road_class=cls,
                              start_lat=la1, start_lng=ln1, end_lat=la2, end_lng=ln2, length_km=km,
                              curvature=curv, gradient_percent=grad, lanes=lanes,
                              speed_limit_kmh=limit, lit=lit, accident_prone=ap, is_demo=True)
            db.add(seg)
            db.flush()
        seg_map[code] = seg
    db.commit()
    for code, name, stype, seg_code, lat, lng in SENSORS:
        if db.query(Sensor).filter_by(code=code).first():
            continue
        seg = seg_map[seg_code]
        db.add(Sensor(code=code, name=name, sensor_type=stype, road_segment_id=seg.id,
                      lat=lat, lng=lng, status="online", is_simulated=True,
                      last_heartbeat=datetime.now(timezone.utc)))
    db.commit()
    return seg_map


def seed_resources(db: Session) -> None:
    for code, vtype, lat, lng, caps in AMBULANCES:
        if not db.query(Ambulance).filter_by(code=code).first():
            db.add(Ambulance(code=code, vehicle_type=vtype, lat=lat, lng=lng,
                             availability="available", capabilities=json.dumps(caps),
                             is_simulated=True, response_status="idle"))
    for name, lat, lng, addr, trauma, ed, caps in HOSPITALS:
        if db.query(Hospital).filter_by(name=name).first():
            continue
        h = Hospital(name=name, lat=lat, lng=lng, address=addr, ed_available=ed,
                     trauma_capability=trauma, is_simulated=True, contact="DEMO-0000 (not a real line)")
        db.add(h)
        db.flush()
        for cap in caps:
            db.add(HospitalCapability(hospital_id=h.id, capability=cap, available=True))
    db.commit()


def seed_sample_events(db: Session, seg_map: dict[str, RoadSegment]) -> None:
    """A small, clearly-simulated event history so analytics/heatmap are populated."""
    if db.query(NearMissEvent).count() > 0:
        return
    nh16 = seg_map["WB-NH16-KM112-113"]
    sh60 = seg_map["WB-SH60-KM018-019"]
    samples = [
        (nh16, "ttc", 22.3351, 87.3230, "TRK-2211", "CAR-8834", 38.0, 1.8, None, "high", 0.72),
        (nh16, "ttc", 22.3358, 87.3241, "BUS-1177", "MCY-3312", 52.0, 1.2, None, "severe", 0.68),
        (nh16, "sudden_braking", 22.3355, 87.3236, "CAR-5521", None, None, None, None, "moderate", 0.6),
        (nh16, "ttc", 22.3362, 87.3250, "TRK-0091", "CAR-7743", 44.0, 2.4, None, "high", 0.7),
        (nh16, "close_following", 22.3348, 87.3225, "TRK-2211", "CAR-1102", 25.0, None, None, "moderate", 0.65),
        (sh60, "pet", 22.2926, 87.3927, "MCY-7712", "AUT-2093", 41.0, None, 0.9, "high", 0.66),
        (sh60, "pet", 22.2921, 87.3933, "CAR-3318", "TRK-6642", 33.0, None, 1.4, "moderate", 0.6),
        (sh60, "dangerous_overtake", 22.2929, 87.3922, "CAR-9021", None, None, None, None, "high", 0.62),
    ]
    for i, (seg, etype, lat, lng, va, vb, rel, ttc, pet, sev, conf) in enumerate(samples):
        db.add(NearMissEvent(
            road_segment_id=seg.id, event_type=etype, lat=lat, lng=lng,
            vehicle_a=va, vehicle_b=vb, relative_speed_kmh=rel, ttc_seconds=ttc, pet_seconds=pet,
            severity=sev, confidence=conf, sensor_source="simulated", verification_status="verified",
            created_at=NOW - timedelta(days=9 * (len(samples) - i), hours=3),
        ))
    # A couple of historical simulated risk assessments
    for score, cat, adv, code in ((28, "moderate", 60, "WB-NH16-KM112-113"),
                                  (64, "high", 44, "WB-NH16-KM112-113"),
                                  (18, "low", 66, "WB-NH16-KM114-115")):
        db.add(RiskAssessment(road_segment_id=seg_map[code].id, risk_score=score, category=cat,
                              factors=json.dumps([{"code": "seed", "label": "Seeded simulated assessment", "points": score}]),
                              advisory_speed_kmh=adv, confidence=0.6, data_source="simulated",
                              created_at=NOW - timedelta(days=2)))
    db.commit()


def seed_vehicle_telemetry(db: Session, seg_map: dict[str, RoadSegment]) -> None:
    """Give the demo in-vehicle fleet (sensor_type='vehicle') some recent, clearly
    estimated telemetry so the 'installed in cars' story is demonstrable on first
    load. This is SIMULATED onboard data — raw_source='estimated', never 'real',
    and it carries meta.source='in-vehicle-sdk' so it is traceable to the SDK.
    """
    if db.query(TelemetryEvent).join(Sensor).filter(Sensor.sensor_type == "vehicle").count() > 0:
        return
    vehicles = db.query(Sensor).filter_by(sensor_type="vehicle").all()
    if not vehicles:
        return
    now = datetime.now(timezone.utc)
    tracks = ["tok-a1b2", "tok-c3d4", "tok-e5f6", "tok-9a8b"]
    for i, v in enumerate(vehicles):
        base = 55 + i * 12  # distinct cruising speeds per demo car
        for j in range(4):
            t = now - timedelta(minutes=6 * (j + 1))
            observed = t.isoformat().replace("+00:00", "Z")
            meta = json.dumps({
                "method": "obd-can", "calibration_ref": "CAL-DEMO",
                "source": "in-vehicle-sdk", "vehicle_id": f"veh-anon-{v.code[-3:].lower()}",
                "trip_id": tracks[i % len(tracks)],
            })
            db.add(TelemetryEvent(
                sensor_id=v.id, road_segment_id=v.road_segment_id,
                vehicle_track_id=tracks[(i + j) % len(tracks)],
                vehicle_type="car" if "sedan" in v.name.lower() or "truck" in v.name.lower() else "unknown",
                speed_kmh=float(base + (j % 3) * 4), heading_deg=90.0,
                lat=v.lat, lng=v.lng, event_type="vehicle",
                raw_source="estimated", observed_at=t, meta=meta,
                created_at=t,
            ))
    db.commit()


def seed_all(db: Session) -> None:
    """Full DEMO dataset: known-password accounts + simulated roads/resources/events.
    Never call this in production — main.py gates it on `seed_demo_data`."""
    seed_roles_users(db)
    seg_map = seed_roads_sensors(db)
    seed_resources(db)
    seed_sample_events(db, seg_map)
    seed_vehicle_telemetry(db, seg_map)
