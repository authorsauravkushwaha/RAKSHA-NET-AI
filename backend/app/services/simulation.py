"""
RAKSHA-NET simulation engine.

Scenarios are deterministic, repeatable scripts that drive the REAL backend
services (risk engine, near-miss engine, crash state machine, LifeBridge) —
not fake UI shortcuts. Everything produced by the simulator is tagged
'simulated'. Safety note: the simulator never contacts real emergency services.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from collections import deque
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models import (Ambulance, CrashIncident, EmergencyAssignment, Hospital,
                        IncidentEvidence, NearMissEvent, RiskAssessment, RiskHotspot,
                        RoadSegment, Sensor, SensorHeartbeat, TelemetryEvent,
                        SimulationScenario, Alert, NotificationHistory, AmbulanceLocation)
from app.services import routing
from app.services.audit import create_alert, write_audit
from app.services.crash_detection import CORROBORATION_SIGNALS, evaluate_verification
from app.services.emergency import HospitalCandidate, score_hospitals, select_ambulance
from app.services.near_miss import ConflictInput, compute_conflict, hotspot_recommendation
from app.services.risk_engine import RiskInput, evaluate_risk

log = logging.getLogger("rakshanet.simulation")

SCENARIO_META = {
    "normal_highway": ("Scenario 1 — Normal highway", "Clear weather, free-flow traffic. Risk stays low."),
    "overspeed": ("Scenario 2 — Over-speeding on rural road", "A vehicle exceeds the configured limit; RiskCast raises a warning."),
    "rain_curve": ("Scenario 3 — Rain and sharp curve", "Rain + curvature degrade conditions; advisory speed drops with explanation."),
    "near_miss": ("Scenario 4 — Dangerous near-miss", "Two vehicles conflict; Near-Miss Memory records the event and updates the hotspot."),
    "crash": ("Scenario 5 — Crash detection", "Deceleration + impact signals corroborate; incident auto-verifies; emergency case created."),
    "emergency_routing": ("Scenario 6 — Emergency routing", "Verified incident; ambulance + hospital suitability computed with one blocked route."),
    "network_failure": ("Scenario 7 — Network failure", "Gateway drops; events are queued locally, then synced on restore."),
    "false_alarm": ("Scenario 8 — False alarm", "Pothole braking looks like a crash; stays SUSPECTED until a human operator rejects it."),
    "vehicle_convoy": ("Scenario 9 — In-vehicle fleet streaming", "Demo cars (sensor_type='vehicle') stream estimated telemetry via the in-vehicle SDK contract."),
}


class SimulationService:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._state: dict = {
            "running": False,
            "scenario": None,
            "speed": 1.0,
            "started_at": None,
            "queued_messages": 0,
            "gateway_online": True,
            "tick": 0,
        }
        self._log: deque[dict] = deque(maxlen=250)

    # ------------------------------------------------------------------ helpers
    def _entry(self, kind: str, message: str, data: dict | None = None) -> None:
        entry = {"ts": datetime.now(timezone.utc).isoformat(), "kind": kind,
                 "message": message, "data": data or {}}
        with self._lock:
            self._log.append(entry)
        log.info("[sim] %s", message)

    def log_entries(self) -> list[dict]:
        with self._lock:
            return list(self._log)

    def status(self) -> dict:
        with self._lock:
            state = dict(self._state)
            state["log"] = list(self._log)[-60:]
        state["scenarios"] = [
            {"id": k, "title": v[0], "description": v[1]} for k, v in SCENARIO_META.items()
        ]
        state["mode"] = "simulation"
        return state

    def _sleep(self, seconds: float) -> bool:
        return not self._stop.wait(seconds / max(0.1, self._state.get("speed") or 1.0))

    # ------------------------------------------------------------------ control
    def start(self, scenario: str, speed: float = 1.0) -> dict:
        if scenario not in SCENARIO_META:
            raise ValueError(f"Unknown scenario '{scenario}'. Valid: {sorted(SCENARIO_META)}")
        with self._lock:
            if self._state["running"]:
                raise RuntimeError("A simulation is already running; stop it first")
            self._stop.clear()
            self._state.update(running=True, scenario=scenario, speed=speed,
                               started_at=datetime.now(timezone.utc).isoformat(),
                               queued_messages=0, gateway_online=True, tick=0)
        self._thread = threading.Thread(target=self._run, args=(scenario,), daemon=True, name=f"sim-{scenario}")
        self._thread.start()
        return self.status()

    def stop(self) -> dict:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5)
        with self._lock:
            self._state["running"] = False
            self._state["stopped_at"] = datetime.now(timezone.utc).isoformat()
        self._entry("info", "Simulation stopped by operator")
        return self.status()

    def reset(self) -> dict:
        """Wipe operational tables and re-seed the demo baseline.
        Destructive by design — only permitted when the deployment runs the demo dataset."""
        from app.core.config import get_settings
        if not get_settings().seed_demo_data:
            raise PermissionError("Demo reset is disabled: this deployment does not run the demo dataset "
                                  "(SEED_DEMO_DATA=false). Resetting would delete real incident records.")
        self.stop()
        db = SessionLocal()
        try:
            from app.models import RoutingRecord
            # Delete in FK-safe order: children before parents.
            for model in (TelemetryEvent, RiskAssessment, NearMissEvent, RiskHotspot,
                          NotificationHistory, Alert, IncidentEvidence,
                          EmergencyAssignment, RoutingRecord, AmbulanceLocation,
                          CrashIncident):
                db.query(model).delete(synchronize_session=False)
            db.query(Sensor).update({"status": "online"}, synchronize_session=False)
            db.query(Ambulance).update(
                {"availability": "available", "assigned_incident_id": None, "response_status": "idle"},
                synchronize_session=False)
            db.commit()
            from app.services.seed import seed_all
            seed_all(db)
        finally:
            db.close()
        with self._lock:
            self._log.clear()
            self._state.update(queued_messages=0, gateway_online=True, tick=0, running=False, scenario=None)
        self._entry("info", "Demo state reset to seed baseline")
        return self.status()

    # ------------------------------------------------------------------ runner
    def _run(self, scenario: str) -> None:
        try:
            handler = {
                "normal_highway": self._scenario_normal,
                "overspeed": self._scenario_overspeed,
                "rain_curve": self._scenario_rain_curve,
                "near_miss": self._scenario_near_miss,
                "crash": self._scenario_crash,
                "emergency_routing": self._scenario_emergency_routing,
                "network_failure": self._scenario_network_failure,
                "false_alarm": self._scenario_false_alarm,
                "vehicle_convoy": self._scenario_vehicle_convoy,
            }[scenario]
            db = SessionLocal()
            try:
                handler(db)
            finally:
                db.close()
        except Exception:
            log.exception("simulation scenario %s failed", scenario)
            self._entry("error", f"Scenario '{scenario}' failed — see server log")
        finally:
            with self._lock:
                self._state["running"] = False
            self._entry("info", f"Scenario '{scenario}' completed")

    def _segment(self, db: Session, code: str) -> RoadSegment:
        return db.query(RoadSegment).filter_by(code=code).first()

    def _record_risk(self, db: Session, seg: RoadSegment | None, inp: RiskInput, note: str) -> None:
        from app.core.config import get_settings
        s = get_settings()
        res = evaluate_risk(inp, (s.risk_threshold_moderate, s.risk_threshold_high, s.risk_threshold_critical))
        db.add(RiskAssessment(
            road_segment_id=seg.id if seg else None, risk_score=res.risk_score, category=res.category,
            factors=json.dumps([f.as_dict() for f in res.factors]),
            advisory_speed_kmh=res.advisory_speed_kmh, confidence=res.confidence,
            data_source="simulated"))
        db.commit()
        self._entry("risk", f"{note}: score {res.risk_score} ({res.category}), advisory {res.advisory_speed_kmh} km/h",
                    {"factors": [f.as_dict() for f in res.factors], "score": res.risk_score, "category": res.category})
        return res

    # ------------------------------------------------------------- scenarios
    def _scenario_normal(self, db: Session) -> None:
        seg = self._segment(db, "WB-NH16-KM114-115")
        for i, speed in enumerate([62, 66, 71, 58, 68, 74]):
            if not self._sleep(0.8):
                return
            with self._lock:
                self._state["tick"] = i + 1
            db.add(TelemetryEvent(road_segment_id=seg.id, vehicle_track_id=f"SIM-{i:03d}",
                                  vehicle_type="car", speed_kmh=speed, heading_deg=58,
                                  lat=seg.start_lat, lng=seg.start_lng, event_type="vehicle",
                                  raw_source="simulated"))
            db.commit()
            self._record_risk(db, seg, RiskInput(speed_kmh=speed, speed_limit_kmh=seg.speed_limit_kmh,
                                                 curvature=seg.curvature, data_source="simulated"),
                              f"Telemetry tick {i+1}")
        self._entry("info", "Traffic flow normal — no alerts generated (as expected for scenario 1)")

    def _scenario_overspeed(self, db: Session) -> None:
        seg = self._segment(db, "WB-NH16-KM114-115")
        for i, speed in enumerate([78, 86, 94, 103]):
            if not self._sleep(0.9):
                return
            with self._lock:
                self._state["tick"] = i + 1
            db.add(TelemetryEvent(road_segment_id=seg.id, vehicle_track_id="SIM-OVR-1",
                                  vehicle_type="car", speed_kmh=speed, heading_deg=58,
                                  lat=seg.start_lat, lng=seg.start_lng,
                                  event_type="speeding" if speed > seg.speed_limit_kmh else "vehicle",
                                  raw_source="simulated"))
            db.commit()
            res = self._record_risk(db, seg, RiskInput(speed_kmh=speed, speed_limit_kmh=seg.speed_limit_kmh,
                                                       curvature=seg.curvature, data_source="simulated", confidence=0.9),
                                    f"Vehicle SIM-OVR-1 at {speed} km/h (limit {seg.speed_limit_kmh})")
            if speed > seg.speed_limit_kmh:
                create_alert(db, level="danger" if speed >= seg.speed_limit_kmh + 20 else "caution",
                             title=f"Over-speeding on {seg.name}",
                             message=f"Vehicle SIM-OVR-1 travelling at {speed:.0f} km/h (limit {seg.speed_limit_kmh} km/h). Advisory {res.advisory_speed_kmh} km/h.",
                             audience="driver", road_segment_id=seg.id)
                db.commit()
        self._entry("action", "Driver warning issued to connected interfaces (simulated channel)")

    def _scenario_rain_curve(self, db: Session) -> None:
        seg = self._segment(db, "WB-NH16-KM112-113")
        steps = [
            ("Weather deteriorating: light rain 1.2 mm/h, visibility 600 m", 1.2, 600, "dry"),
            ("Rain intensifying to 6.8 mm/h, visibility 260 m, wet surface", 6.8, 260, "wet"),
            ("Heavy rain 9.0 mm/h, visibility 180 m, waterlogged surface", 9.0, 180, "waterlogged"),
        ]
        for i, (note, rain, vis, surface) in enumerate(steps):
            if not self._sleep(1.0):
                return
            with self._lock:
                self._state["tick"] = i + 1
            res = self._record_risk(db, seg, RiskInput(speed_kmh=74, speed_limit_kmh=seg.speed_limit_kmh,
                                                       curvature=seg.curvature, visibility_m=vis,
                                                       rainfall_mmph=rain, surface=surface,
                                                       near_misses_30d=5, data_source="simulated", confidence=0.85),
                                    note)
            create_alert(db, level="danger" if res.risk_score >= 51 else "caution",
                         title="Conditions deteriorating — NH-16 curve",
                         message=f"{note}. RiskCast advisory speed: {res.advisory_speed_kmh} km/h. Factors: {', '.join(f.label for f in res.factors[:4])}",
                         audience="all", road_segment_id=seg.id)
            db.commit()

    def _scenario_near_miss(self, db: Session) -> None:
        seg = self._segment(db, "WB-SH60-KM018-019")
        midpoint_lat, midpoint_lng = 22.2926, 87.3927
        for i, (gap, closing) in enumerate([(90, 55), (45, 55), (18, 62)]):
            if not self._sleep(1.0):
                return
            with self._lock:
                self._state["tick"] = i + 1
            comp = compute_conflict(ConflictInput(path="closing", distance_m=gap, closing_speed_kmh=closing))
            db.add(TelemetryEvent(road_segment_id=seg.id, vehicle_track_id="SIM-NM-A",
                                  vehicle_type="truck", speed_kmh=closing, heading_deg=240,
                                  lat=midpoint_lat + 0.0004, lng=midpoint_lng + 0.0004,
                                  event_type="vehicle", raw_source="simulated"))
            db.commit()
            self._entry("telemetry", f"Forklift/truck SIM-NM-A vs SIM-NM-B — gap {gap} m, TTC {comp.ttc_seconds:.2f}s" if comp.ttc_seconds else "conflict tick")
            if comp.ttc_seconds is not None and comp.ttc_seconds <= 2.0:
                ev = NearMissEvent(road_segment_id=seg.id, event_type="ttc",
                                   lat=midpoint_lat, lng=midpoint_lng,
                                   vehicle_a="SIM-NM-A", vehicle_b="SIM-NM-B",
                                   relative_speed_kmh=comp.relative_speed_kmh,
                                   ttc_seconds=comp.ttc_seconds, severity=comp.severity,
                                   confidence=comp.confidence, sensor_source="simulated",
                                   verification_status="unverified")
                db.add(ev)
                db.commit()
                self._update_hotspot(db, seg, midpoint_lat, midpoint_lng, ev.event_type, comp.severity)
                create_alert(db, level="danger", title="Near-miss detected — SH-60 junction",
                             message=f"TTC {comp.ttc_seconds:.2f}s between SIM-NM-A and SIM-NM-B. Event logged to Near-Miss Memory.",
                             audience="authority", road_segment_id=seg.id)
                db.commit()
                self._entry("near_miss", f"Near-miss event recorded (TTC {comp.ttc_seconds:.2f}s, severity {comp.severity})")
                return

    def _scenario_crash(self, db: Session) -> None:
        seg = self._segment(db, "WB-NH16-KM112-113")
        lat, lng = 22.3355, 87.3236
        if not self._sleep(0.8):
            return
        incident = CrashIncident(road_segment_id=seg.id, lat=lat, lng=lng, state="SUSPECTED",
                                 severity="unknown", vehicles_involved=2, possible_blockage=True,
                                 detection_confidence=0.55, source="simulated",
                                 description="Simulated: sudden deceleration 8.2 m/s² followed by impact signal at NH-16 curve")
        db.add(incident)
        db.flush()
        db.add(IncidentEvidence(incident_id=incident.id, signal_type="deceleration",
                                payload=json.dumps({"decel_mps2": 8.2, "vehicle": "SIM-CR-1"}),
                                confidence=0.7, source="simulated"))
        db.commit()
        self._entry("incident", "SUSPECTED crash — deceleration signal (1 of 2+ required sources)", {"incident_id": incident.id})
        if not self._sleep(1.2):
            return
        db.add(IncidentEvidence(incident_id=incident.id, signal_type="impact",
                                payload=json.dumps({"peak_g": 6.4, "vehicle": "SIM-CR-1"}),
                                confidence=0.85, source="simulated"))
        db.commit()
        self._entry("incident", "Second evidence source: impact sensor (6.4 g)")
        sigs = [e.signal_type for e in db.query(IncidentEvidence).filter_by(incident_id=incident.id)]
        decision = evaluate_verification(incident.state, sigs)
        incident.state = decision.new_state
        incident.detection_confidence = min(0.95, incident.detection_confidence + 0.35)
        db.commit()
        self._entry("incident", f"State machine: SUSPECTED → {decision.new_state} ({decision.reason})",
                    {"incident_id": incident.id, "state": decision.new_state})
        if decision.verified:
            self._auto_recommend_emergency(db, incident)
        create_alert(db, level="critical", title="VERIFIED crash — NH-16 curve (simulated)",
                     message="Incident verified by two independent signals (deceleration + impact). LifeBridge recommendation generated. Human dispatcher must acknowledge.",
                     audience="all", road_segment_id=seg.id, incident_id=incident.id)
        db.commit()

    def _scenario_emergency_routing(self, db: Session) -> None:
        # Ensure a verified incident exists (create one if scenario 5 hasn't run)
        incident = db.query(CrashIncident).filter(CrashIncident.state.in_(["VERIFIED", "DISPATCH_PENDING"]))\
            .order_by(CrashIncident.created_at.desc()).first()
        if incident is None:
            self._entry("info", "No VERIFIED incident found — creating one via crash scenario first")
            self._scenario_crash(db)
            incident = db.query(CrashIncident).order_by(CrashIncident.created_at.desc()).first()
        if incident is None:
            self._entry("error", "Could not establish incident for routing scenario")
            return
        self._auto_recommend_emergency(db, incident, blocked_ambulance_code="AMB-02",
                                       blocked_reason="Simulated road blockage on approach via SH-60")

    def _scenario_network_failure(self, db: Session) -> None:
        gw = db.query(Sensor).filter_by(code="GW-WB-003").first()
        affected = db.query(Sensor).filter_by(road_segment_id=gw.road_segment_id if gw else None).all()
        with self._lock:
            self._state["gateway_online"] = False
        gw.status = "offline"
        db.commit()
        self._entry("network", "Gateway GW-WB-003 disconnected (simulated). Edge node continues local processing and queues telemetry.")
        for i in range(1, 5):
            if not self._sleep(0.8):
                return
            with self._lock:
                self._state["tick"] = i
                self._state["queued_messages"] = i * 3
            # Local-only processing still works — write a locally-buffered risk assessment
            seg = self._segment(db, "WB-R042-KM003-004")
            self._record_risk(db, seg, RiskInput(speed_kmh=52, speed_limit_kmh=seg.speed_limit_kmh,
                                                 curvature=seg.curvature, data_source="simulated",
                                                 confidence=0.35),
                              f"Offline tick {i} (local buffer, confidence lowered)")
            self._entry("network", f"Queued {self._state['queued_messages']} messages on edge node (not lost)")
        if not self._sleep(0.8):
            return
        gw.status = "online"
        for s in affected:
            s.status = "online"
        queued = self._state["queued_messages"]
        with self._lock:
            self._state["gateway_online"] = True
            self._state["queued_messages"] = 0
        db.add(SensorHeartbeat(sensor_id=gw.id, status="online",
                               metrics=json.dumps({"synced_messages": queued, "note": "simulated reconnect sync"})))
        db.commit()
        self._entry("network", f"Connectivity restored — {queued} queued messages synchronized to the platform")

    def _scenario_false_alarm(self, db: Session) -> None:
        seg = self._segment(db, "WB-NH16-KM114-115")
        lat, lng = 22.3500, 87.3400
        incident = CrashIncident(road_segment_id=seg.id, lat=lat, lng=lng, state="SUSPECTED",
                                 severity="unknown", vehicles_involved=None, possible_blockage=False,
                                 detection_confidence=0.45, source="simulated",
                                 description="Simulated: hard braking for a pothole at 22.3500N 87.3400E — single signal only")
        db.add(incident)
        db.flush()
        db.add(IncidentEvidence(incident_id=incident.id, signal_type="deceleration",
                                payload=json.dumps({"decel_mps2": 5.1, "note": "pothole braking"}),
                                confidence=0.5, source="simulated"))
        db.commit()
        self._entry("incident", "SUSPECTED crash created from a single deceleration signal",
                    {"incident_id": incident.id})
        self._entry("action", "Awaiting human operator decision — open Crash Incidents and reject as FALSE_ALARM if confirmed benign. No auto-dispatch will occur.")

    def _scenario_vehicle_convoy(self, db: Session) -> None:
        """Demo cars stream estimated telemetry through the in-vehicle SDK contract.

        Every row is raw_source='estimated' with meta.source='in-vehicle-sdk' so it
        is honest demonstration data (never 'real'). This exercises the exact path a
        car's onboard agent would use: anonymous track id, no plate/VIN, method=obd-can.
        """
        vehicles = db.query(Sensor).filter_by(sensor_type="vehicle").all()
        if not vehicles:
            self._entry("info", "No sensor_type='vehicle' sensors seeded — nothing to stream")
            return
        tracks = ["tok-convoy-a", "tok-convoy-b", "tok-convoy-c", "tok-convoy-d"]
        for i in range(12):
            if not self._sleep(0.5):
                return
            with self._lock:
                self._state["tick"] = i + 1
            for j, v in enumerate(vehicles):
                speed = 58 + (i * 3 + j * 7) % 35
                is_speeding = speed > 80
                meta = {
                    "method": "obd-can", "calibration_ref": "CAL-DEMO",
                    "source": "in-vehicle-sdk",
                    "vehicle_id": f"veh-anon-{v.code[-3:].lower()}",
                    "trip_id": tracks[(i + j) % len(tracks)],
                }
                db.add(TelemetryEvent(
                    sensor_id=v.id, road_segment_id=v.road_segment_id,
                    vehicle_track_id=tracks[(i + j) % len(tracks)],
                    vehicle_type="car", speed_kmh=float(speed), heading_deg=90.0,
                    lat=v.lat, lng=v.lng,
                    event_type="speeding" if is_speeding else "vehicle",
                    raw_source="estimated", meta=json.dumps(meta)))
            db.commit()
            self._entry("telemetry", f"convoy tick {i+1}: {len(vehicles)} onboard units streaming (estimated)")
        self._entry("info", "In-vehicle convoy demo complete — telemetry is estimated/demo, not field-measured")

    # ------------------------------------------------------------- internals
    def _update_hotspot(self, db: Session, seg: RoadSegment, lat: float, lng: float,
                        event_type: str, severity: str) -> None:
        weight = {"low": 1, "moderate": 2, "high": 3, "severe": 4}.get(severity, 2)
        hotspot = db.query(RiskHotspot).filter_by(road_segment_id=seg.id).first()
        if hotspot is None:
            hotspot = RiskHotspot(road_segment_id=seg.id, lat=lat, lng=lng,
                                  near_miss_count=1, severity_weight=weight,
                                  dominant_event_type=event_type,
                                  last_event_at=datetime.now(timezone.utc))
            db.add(hotspot)
        else:
            hotspot.near_miss_count += 1
            hotspot.severity_weight += weight
            hotspot.last_event_at = datetime.now(timezone.utc)
            if hotspot.severity_weight and event_type:
                hotspot.dominant_event_type = event_type
        hotspot.recommendation = hotspot_recommendation(hotspot.near_miss_count, hotspot.dominant_event_type)
        db.commit()

    def _auto_recommend_emergency(self, db: Session, incident: CrashIncident,
                                  blocked_ambulance_code: str | None = None,
                                  blocked_reason: str = "") -> None:
        ambulances = db.query(Ambulance).filter(Ambulance.availability == "available").all()
        if blocked_ambulance_code:
            blocked = [a for a in ambulances if a.code == blocked_ambulance_code]
            ambulances = [a for a in ambulances if a.code != blocked_ambulance_code]
            if blocked:
                self._entry("routing", f"{blocked_ambulance_code} excluded — {blocked_reason or 'route blocked'}")
        best = select_ambulance(ambulances, incident.lat, incident.lng, routing.compute_route)
        hospitals = db.query(Hospital).all()
        candidates = [HospitalCandidate(id=h.id, name=h.name, lat=h.lat, lng=h.lng,
                                        ed_available=h.ed_available, trauma_capability=h.trauma_capability,
                                        capabilities=[c.capability for c in h.capabilities])
                      for h in hospitals]
        scores = score_hospitals(candidates, routing.compute_route, incident.lat, incident.lng)
        top = next((s for s in scores if s.suitable), None)
        assignment = EmergencyAssignment(
            incident_id=incident.id,
            ambulance_id=best[0].id if best else None,
            recommended_hospital_id=top.hospital_id if top else None,
            route=json.dumps({
                "ambulance": best[1] if best else None,
                "hospital_scores": [vars(s) for s in scores],
            }, default=str),
            eta_minutes=(best[1]["duration_min"] + (top.eta_minutes if top else 0)) if best else None,
            distance_km=best[1]["distance_km"] if best else None,
            routing_provider=(top.routing_provider if top else "none"),
            route_live=bool(top.route_live) if top else False,
            status="recommended", recommended_by="system",
        )
        db.add(assignment)
        incident.state = "DISPATCH_PENDING" if incident.state == "VERIFIED" else incident.state
        db.commit()
        self._entry("recommendation",
                    f"LifeBridge: ambulance {best[0].code if best else 'NONE'} (ETA {best[1]['duration_min']:.1f} min) → hospital {top.name if top else 'NONE SUITABLE'} (suitability {top.suitability if top else 0})",
                    {"incident_id": incident.id, "assignment_id": assignment.id,
                     "note": "Recommendation only — dispatcher must acknowledge; no real emergency call is made"})


simulation_service = SimulationService()
