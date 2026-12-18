"""
Routing abstraction.

Providers:
  * osrm  — live OpenStreetMap routing via a configurable OSRM server (OSRM_URL).
            Used only when configured and reachable; otherwise falls back.
  * fallback-haversine — great-circle estimate with a road-circuity factor.
            ALWAYS labelled live=False so the UI can show 'simulated route'.
Never invents a travel time silently: callers receive provider + live flag.
"""
from __future__ import annotations

import json
import urllib.request

from app.core.config import get_settings
from app.services.risk_engine import haversine_km

ROAD_CIRCUITY = 1.35       # rural roadways are typically ~35% longer than crow-flies
FALLBACK_SPEED_KMH = 45    # conservative mixed-road average for estimates


def _route_osrm(osrm_url: str, o_lat, o_lng, d_lat, d_lng, timeout: float) -> dict:
    url = f"{osrm_url.rstrip('/')}/route/v1/driving/{o_lng},{o_lat};{d_lng},{d_lat}?overview=false"
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        data = json.loads(resp.read().decode())
    if data.get("code") != "Ok" or not data.get("routes"):
        raise RuntimeError(f"OSRM returned code={data.get('code')}")
    r = data["routes"][0]
    return {
        "provider": "osrm",
        "live": True,
        "distance_km": round(r["distance"] / 1000.0, 2),
        "duration_min": round(r["duration"] / 60.0, 1),
        "geometry": None,
    }


def _route_fallback(o_lat, o_lng, d_lat, d_lng) -> dict:
    straight = haversine_km(o_lat, o_lng, d_lat, d_lng)
    dist = straight * ROAD_CIRCUITY
    return {
        "provider": "fallback-haversine",
        "live": False,
        "distance_km": round(dist, 2),
        "duration_min": round(dist / FALLBACK_SPEED_KMH * 60.0, 1),
        "geometry": None,
        "note": "Estimated from straight-line distance with circuity factor; not turn-by-turn.",
    }


def compute_route(o_lat: float, o_lng: float, d_lat: float, d_lng: float) -> dict:
    settings = get_settings()
    if settings.osrm_url:
        try:
            return _route_osrm(settings.osrm_url, o_lat, o_lng, d_lat, d_lng, settings.routing_timeout_seconds)
        except Exception as exc:
            result = _route_fallback(o_lat, o_lng, d_lat, d_lng)
            result["note"] = f"OSRM unavailable ({exc}); used fallback estimate."
            return result
    return _route_fallback(o_lat, o_lng, d_lat, d_lng)
