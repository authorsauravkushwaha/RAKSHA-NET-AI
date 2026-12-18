"""
Global search with typo tolerance — Elasticsearch when configured, plus an
always-available local fuzzy fallback so the UI NEVER dead-ends on
"nothing found": misspellings return *related* results with a suggestion.

Providers (reported in every response as `provider`):
  * "elasticsearch"  — multi-match query, fuzziness=AUTO, across segments,
                       hospitals, ambulances, sensors, incidents.
  * "local-fuzzy"    — difflib closeness over the same corpus (dev/CI default).
                       Not a substitute for ES at scale; clearly labelled.
"""
from __future__ import annotations

import difflib
import logging
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Ambulance, CrashIncident, Hospital, RoadSegment, Sensor

log = logging.getLogger("rakshanet.search")

_INDEX = {
    "segments": RoadSegment,
    "hospitals": Hospital,
    "ambulances": Ambulance,
    "sensors": Sensor,
    "incidents": CrashIncident,
}

_LABEL = {"segments": lambda s: f"{s.code} — {s.name}",
          "hospitals": lambda h: h.name,
          "ambulances": lambda a: f"{a.code} ({a.vehicle_type})",
          "sensors": lambda x: f"{x.code} — {x.name}",
          "incidents": lambda i: f"Incident {str(i.id)[:8]} — {i.state}"}


def _corpus(db: Session) -> dict[str, list[tuple[str, str, str]]]:
    """id -> (label, haystack) per group. Compact; intended for ≤ thousands of rows."""
    out: dict[str, list[tuple[str, str, str]]] = {}
    segs = db.query(RoadSegment).all()
    out["segments"] = [(str(s.id), f"{s.code} {s.name} {s.highway}", f"segment:{s.code}") for s in segs]
    out["hospitals"] = [(str(h.id), f"{h.name} trauma {h.trauma_capability or ''} {h.address}", f"hospital:{h.name}") for h in db.query(Hospital).all()]
    out["ambulances"] = [(str(a.id), f"{a.code} {a.vehicle_type}", f"ambulance:{a.code}") for a in db.query(Ambulance).all()]
    out["sensors"] = [(str(x.id), f"{x.code} {x.name} {x.sensor_type}", f"sensor:{x.code}") for x in db.query(Sensor).all()]
    out["incidents"] = [(str(i.id), f"incident {i.id} {i.state} confidence {i.detection_confidence}", f"incident:{str(i.id)[:8]}") for i in db.query(CrashIncident).all()]
    return out


def _local_fuzzy(q: str, db: Session, limit: int) -> dict[str, Any]:
    corpus = _corpus(db)
    all_labels = [label for items in corpus.values() for _, label, _ in items]
    suggestion = None
    close = difflib.get_close_matches(q.lower(), [l.lower() for l in all_labels], n=1, cutoff=0.55)
    if close:
        suggestion = close[0]
    results: dict[str, list[dict]] = {}
    for group, items in corpus.items():
        scored = []
        for oid, hay, label in items:
            hay_l = hay.lower()
            if q.lower() in hay_l:
                score = 1.0
            else:
                score = difflib.SequenceMatcher(None, q.lower(), hay_l).ratio()
                token_best = max((difflib.SequenceMatcher(None, q.lower(), tok).ratio()
                                  for tok in hay_l.split()), default=0.0)
                score = max(score, token_best)
            if score >= 0.45:
                scored.append((score, oid, label))
        scored.sort(reverse=True, key=lambda t: t[0])
        if scored:
            results[group] = [{"id": oid, "label": label.split(":", 1)[-1] if ":" in label else label,
                               "score": round(sc, 3)} for sc, oid, label in scored[:limit]]
    total = sum(len(v) for v in results.values())
    if total == 0 and suggestion:
        # retry with the corrected suggestion instead of returning nothing
        retry = _local_fuzzy(suggestion, db, limit)
        retry["suggestion"] = suggestion
        retry["provider"] = "local-fuzzy"
        return retry
    return {"query": q, "provider": "local-fuzzy", "suggestion": suggestion,
            "total": total, "results": results,
            "note": "Related results, not exact matches — local fuzzy matcher (set ELASTICSEARCH_URL for ES)."}


def _es_search(q: str, limit: int) -> dict[str, Any] | None:
    settings = get_settings()
    if not settings.elasticsearch_url:
        return None
    try:
        from elasticsearch import Elasticsearch
        es = Elasticsearch(settings.elasticsearch_url, request_timeout=3)
        resp = es.search(index="rakshanet-*", body={
            "query": {"multi_match": {"query": q, "fuzziness": "AUTO",
                                      "fields": ["label^2", "body"]}},
            "size": limit * 5})
    except Exception as exc:
        log.warning("Elasticsearch unavailable (%s) — falling back to local fuzzy matcher", exc)
        return None
    results: dict[str, list[dict]] = {}
    for hit in resp.get("hits", {}).get("hits", []):
        src = hit.get("_source", {})
        group = src.get("group", "other")
        results.setdefault(group, []).append(
            {"id": src.get("id"), "label": src.get("label"), "score": round(hit.get("_score", 0.0), 3)})
    results = {g: v[:limit] for g, v in results.items()}
    suggestion = None
    sugg = resp.get("suggest", {}).get("did_you_mean", [])
    if sugg and sugg[0].get("options"):
        suggestion = sugg[0]["options"][0].get("text")
    return {"query": q, "provider": "elasticsearch", "suggestion": suggestion,
            "total": sum(len(v) for v in results.values()), "results": results,
            "note": "Elasticsearch fuzzy multi-match (fuzziness=AUTO)."}


def search_all(q: str, db: Session, limit: int = 5) -> dict[str, Any]:
    q = (q or "").strip()
    if len(q) < 2:
        return {"query": q, "provider": "none", "total": 0, "results": {},
                "suggestion": None, "note": "Type at least 2 characters."}
    es_result = _es_search(q, limit)
    if es_result is not None:
        return es_result
    return _local_fuzzy(q, db, limit)
