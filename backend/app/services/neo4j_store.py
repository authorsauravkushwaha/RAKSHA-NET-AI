"""
Neo4j — relationship graph for corridor intelligence.

Model (property-graph, all project-scoped):
  (:Segment {code})-[:MONITORED_BY]->(:Sensor {code, type})
  (:Segment)-[:HAD_INCIDENT {at, state}]->(:Incident {id})
  (:Incident)-[:DISPATCHED {suitability, eta_min}]->(:Ambulance {code})
  (:Incident)-[:TRANSFERRED_TO]->(:Hospital {name})
  (:Segment)-[:ADJACENT {km}]->(:Segment)

Why a graph here: multi-hop questions are natural in Cypher and awkward in SQL —
e.g. "all incidents within 2 hops of this sensor and the ambulances that served
them", coverage gaps, or learning corridors from incident adjacency.
PostgreSQL keeps the transactional truth; Neo4j is a derived, rebuildable read model
(sync-on-write hooks + periodic reconcile). When NEO4J_URI is unset, every function
is a documented no-op returning False and the API never depends on the graph.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from app.core.config import get_settings

log = logging.getLogger("rakshanet.neo4j")

_driver = None


def mode() -> str:
    return "neo4j" if get_settings().neo4j_uri else "disabled"


def neo4j_enabled() -> bool:
    return bool(get_settings().neo4j_uri)


def _get_driver():
    global _driver
    if _driver is None:
        settings = get_settings()
        from neo4j import GraphDatabase
        _driver = GraphDatabase.driver(settings.neo4j_uri,
                                       auth=(settings.neo4j_user, settings.neo4j_password or None))
    return _driver


CYPHER_SYNC_INCIDENT = """
MERGE (s:Segment {code: $segment_code})
MERGE (i:Incident {id: $incident_id})
  SET i.state = $state, i.confidence = $confidence, i.updated_at = datetime($updated_at)
MERGE (s)-[:HAD_INCIDENT]->(i)
"""

CYPHER_SYNC_DISPATCH = """
MERGE (i:Incident {id: $incident_id})
MERGE (a:Ambulance {code: $ambulance_code})
MERGE (h:Hospital {name: $hospital_name})
MERGE (i)-[r:DISPATCHED {ambulance: $ambulance_code}]->(a)
  SET r.suitability = $suitability, r.eta_minutes = $eta_minutes, r.at = datetime($at)
MERGE (i)-[:TRANSFERRED_TO]->(h)
"""

CYPHER_NEARBY_OF_SENSOR = """
MATCH (s:Segment)-[:MONITORED_BY]->(sen:Sensor {code: $sensor_code})
MATCH (s)-[:HAD_INCIDENT]->(i:Incident)
RETURN s.code AS segment, collect(i.id) AS incidents
ORDER BY size(incidents) DESC LIMIT 10
"""


def sync_incident(segment_code: str, incident_id: str, state: str, confidence: float) -> bool:
    if not neo4j_enabled():
        return False
    try:
        driver = _get_driver()
        with driver.session() as session:
            session.run(CYPHER_SYNC_INCIDENT, segment_code=segment_code, incident_id=incident_id,
                        state=state, confidence=float(confidence),
                        updated_at=datetime.now(timezone.utc).isoformat())
        return True
    except Exception as exc:
        log.warning("neo4j sync_incident failed (soft-fail, postgres is source of truth): %s", exc)
        return False


def sync_dispatch(incident_id: str, ambulance_code: str, hospital_name: str,
                  suitability: float | None, eta_minutes: float | None) -> bool:
    if not neo4j_enabled():
        return False
    try:
        driver = _get_driver()
        with driver.session() as session:
            session.run(CYPHER_SYNC_DISPATCH, incident_id=incident_id,
                        ambulance_code=ambulance_code, hospital_name=hospital_name,
                        suitability=suitability, eta_minutes=eta_minutes,
                        at=datetime.now(timezone.utc).isoformat())
        return True
    except Exception as exc:
        log.warning("neo4j sync_dispatch failed (soft-fail): %s", exc)
        return False


def graph_report() -> dict[str, Any]:
    return {"enabled": neo4j_enabled(), "uri": get_settings().neo4j_uri or None,
            "read_model": "derived — rebuildable from Postgres via sync hooks"}
