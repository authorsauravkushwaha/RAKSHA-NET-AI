"""Search fallback matcher, Mongo store (mongomock), Cassandra/Neo4j guard rails."""
from __future__ import annotations

import mongomock
import pytest

from app.core.config import get_settings
from app.services import mongo_store, search as search_service
from app.services import cassandra_store, neo4j_store


def test_local_fuzzy_returns_related_not_empty(db_session):
    # "Kharagpur" typo'd as "Kharagpoor" must still return the segment/hospital
    out = search_service.search_all("Kharagpoor", db_session, limit=3)
    assert out["provider"] in ("local-fuzzy", "elasticsearch")
    assert out["total"] >= 1, "misspelling must still yield related results"


def test_local_fuzzy_gibberish_gets_suggestion_or_empty_but_never_raises(db_session):
    out = search_service.search_all("zzzzqqqxv", db_session, limit=3)
    assert out["total"] >= 0  # never raises; may attach suggestion
    assert out["provider"] in ("local-fuzzy", "elasticsearch")


def test_search_requires_two_chars(db_session):
    out = search_service.search_all("a", db_session)
    assert out["total"] == 0 and "2 characters" in out["note"]


def test_mongo_store_roundtrip(monkeypatch):
    fake = mongomock.MongoClient()
    monkeypatch.setattr(mongo_store, "_client", fake)
    monkeypatch.setattr(get_settings(), "mongo_url", "mongodb://example:27017")
    inserted = mongo_store.store_evidence_blob("incident-1", "radar", {"peak": 12}, "t@raksha.net")
    assert inserted
    rows = mongo_store.list_evidence_blobs("incident-1")
    assert rows and rows[0]["blob"]["peak"] == 12


def test_mongo_disabled_is_explicit(monkeypatch):
    monkeypatch.setattr(get_settings(), "mongo_url", "")
    mongo_store._client = None
    assert mongo_store.mode() == "disabled"
    assert mongo_store.store_evidence_blob("i", "k", {}, "u") is None


def test_cassandra_disabled_returns_false(monkeypatch):
    monkeypatch.setattr(get_settings(), "cassandra_hosts", "")
    assert cassandra_store.write_telemetry({"sensor_code": "GW-1"}) is False
    assert cassandra_store.mode() == "disabled"


def test_neo4j_disabled_is_noop(monkeypatch):
    monkeypatch.setattr(get_settings(), "neo4j_uri", "")
    assert neo4j_store.sync_incident("S", "I", "VERIFIED", 0.9) is False
    assert neo4j_store.graph_report()["enabled"] is False


def test_neo4j_cypher_preserves_contract():
    assert "MERGE (s:Segment" in neo4j_store.CYPHER_SYNC_INCIDENT
    assert "HAD_INCIDENT" in neo4j_store.CYPHER_SYNC_INCIDENT
    assert "DISPATCHED" in neo4j_store.CYPHER_SYNC_DISPATCH
    assert "TRANSFERRED_TO" in neo4j_store.CYPHER_SYNC_DISPATCH
