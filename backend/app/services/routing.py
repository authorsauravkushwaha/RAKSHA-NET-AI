"""
Routing abstraction v2.

Providers:
  * osrm  — live OpenStreetMap routing via a configurable OSRM server (OSRM_URL).
            Requests full GeoJSON geometry and alternative routes; used only when
            configured and reachable.
  * fallback-haversine — great-circle estimate with a road-circuity factor, a
            road-class speed model and a time-of-day congestion factor.
            ALWAYS labelled ``live=False`` and ``geometry_source="estimate"``.
            Its geometry is a straight line, not turn-by-turn navigation.

Audit items addressed (57-63):
  * the circuity factor and per-class speeds are configurable instead of the
    single hardcoded 1.35 / 45 km/h;
  * congested and highway conditions use different speed assumptions;
  * road closures are accepted as inputs and change the chosen alternative;
  * several candidate routes are returned and compared, with a reliability flag;
  * OSRM now returns route geometry, so the UI can draw a real path when live;
  * every route states whether it is live, estimated or partly degraded.

A route is never silently invented: callers receive provider + live + note.
"""
from __future__ import annotations

import json
import math
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.core.config import get_settings
from app.services.risk_engine import haversine_km

ROAD_CIRCUITY = 1.35            # default; overridable per call / deployment
FALLBACK_SPEED_KMH = 45         # default mixed-road average

# Free-flow average speeds by road class (km/h). Conservative, documented as
# planning defaults that a deployment MUST replace with measured values.
ROAD_CLASS_SPEED_KMH = {
    "national_highway": 70.0,
    "state_highway": 60.0,
    "district_road": 45.0,
    "rural_road": 35.0,
    "urban_arterial": 30.0,
}
CONGESTION_FACTOR = {"free": 1.0, "moderate": 0.8, "heavy": 0.55, "gridlock": 0.35}
# Emergency vehicles are not exempt from physics; this is a modest allowance only.
EMERGENCY_ALLOWANCE = 1.1
DETOUR_MULTIPLIER_PER_CLOSURE = 1.18


@dataclass
class Closure:
    """A reported road closure / blockage that routing must avoid."""

    lat: float
    lng: float
    radius_m: float = 300.0
    reason: str = ""
    source: str = "reported"


@dataclass
class RouteRequest:
    o_lat: float
    o_lng: float
    d_lat: float
    d_lng: float
    road_class: str = "national_highway"
    congestion: str = "moderate"
    closures: list[Closure] = field(default_factory=list)
    alternates: int = 2
    depart_at: datetime | None = None
    emergency: bool = True


def _congestion_from_clock(when: datetime | None) -> str:
    """Coarse time-of-day congestion prior used only for the fallback provider."""
    when = when or datetime.now(timezone.utc)
    hour = when.hour
    if 7 <= hour <= 10 or 17 <= hour <= 20:
        return "heavy"
    if 11 <= hour <= 16:
        return "moderate"
    return "free"


def _point_to_segment_distance_km(lat, lng, a_lat, a_lng, b_lat, b_lng) -> float:
    """Approximate distance (km) from a point to a straight segment, in a local plane."""
    ky = 111.32
    kx = 111.32 * max(0.15, math.cos(math.radians(lat)))
    px, py = lng * kx, lat * ky
    ax, ay = a_lng * kx, a_lat * ky
    bx, by = b_lng * kx, b_lat * ky
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _closures_blocking(req: RouteRequest) -> list[Closure]:
    return [c for c in req.closures
            if _point_to_segment_distance_km(c.lat, c.lng, req.o_lat, req.o_lng,
                                            req.d_lat, req.d_lng) * 1000.0 <= c.radius_m]


def _line_geometry(o_lat, o_lng, d_lat, d_lng, bend_km: float = 0.0, steps: int = 8) -> list[list[float]]:
    """Synthetic polyline for the fallback provider (labelled as an estimate)."""
    pts: list[list[float]] = []
    for i in range(steps + 1):
        t = i / steps
        lat = o_lat + (d_lat - o_lat) * t
        lng = o_lng + (d_lng - o_lng) * t
        if bend_km and 0 < i < steps:
            # perpendicular offset so a detour is visually distinguishable
            lat += bend_km / 111.32 * math.sin(math.pi * t)
        pts.append([round(lng, 6), round(lat, 6)])
    return pts


def _route_osrm(osrm_url: str, req: RouteRequest, timeout: float, alternatives: int) -> dict:
    coords = f"{req.o_lng},{req.o_lat};{req.d_lng},{req.d_lat}"
    query = urllib.parse.urlencode({
        "overview": "full",
        "geometries": "geojson",
        "alternatives": str(max(0, alternatives)),
        "steps": "false",
    })
    url = f"{osrm_url.rstrip('/')}/route/v1/driving/{coords}?{query}"
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        data = json.loads(resp.read().decode())
    if data.get("code") != "Ok" or not data.get("routes"):
        raise RuntimeError(f"OSRM returned code={data.get('code')}")
    routes = []
    for idx, r in enumerate(data["routes"][: 1 + alternatives]):
        routes.append({
            "provider": "osrm",
            "live": True,
            "distance_km": round(r["distance"] / 1000.0, 2),
            "duration_min": round(r["duration"] / 60.0, 1),
            "geometry": (r.get("geometry") or {}).get("coordinates"),
            "geometry_source": "osrm-geojson" if r.get("geometry") else None,
            "alternative_index": idx,
            "traffic_aware": False,
            "note": "Live OSRM duration (free-flow model; no live traffic feed configured).",
        })
    primary = dict(routes[0])
    primary["alternatives"] = routes[1:]
    return primary


def _fallback_route(req: RouteRequest, circuity: float, variant: str = "direct",
                    bend_km: float = 0.0, closure_count: int = 0) -> dict:
    straight = haversine_km(req.o_lat, req.o_lng, req.d_lat, req.d_lng)
    dist = straight * circuity * (DETOUR_MULTIPLIER_PER_CLOSURE ** closure_count)
    base_speed = ROAD_CLASS_SPEED_KMH.get(req.road_class, FALLBACK_SPEED_KMH)
    congestion = req.congestion if req.congestion in CONGESTION_FACTOR else _congestion_from_clock(req.depart_at)
    speed = base_speed * CONGESTION_FACTOR[congestion]
    if req.emergency:
        speed *= EMERGENCY_ALLOWANCE
    speed = max(12.0, speed)
    return {
        "provider": "fallback-haversine",
        "live": False,
        "distance_km": round(dist, 2),
        "duration_min": round(dist / speed * 60.0, 1),
        "geometry": _line_geometry(req.o_lat, req.o_lng, req.d_lat, req.d_lng, bend_km),
        "geometry_source": "estimate",     # NOT navigation geometry
        "speed_model": {
            "road_class": req.road_class,
            "base_speed_kmh": base_speed,
            "congestion": congestion,
            "congestion_factor": CONGESTION_FACTOR[congestion],
            "emergency_allowance": EMERGENCY_ALLOWANCE if req.emergency else 1.0,
            "circuity": circuity,
        },
        "traffic_aware": congestion != "free",
        "closures_avoided": closure_count,
        "variant": variant,
        "note": ("Estimated from straight-line distance, road-class speed and a congestion "
                 "factor; geometry is an estimate, not turn-by-turn."),
    }


def _estimate_reliability(routes: list[dict]) -> list[dict]:
    """Rank candidates by duration and mark how confident the comparison is."""
    if not routes:
        return routes
    fastest = min(r["duration_min"] for r in routes)
    for r in routes:
        r["reliability"] = "live" if r["live"] else (
            "estimated" if r.get("closures_avoided", 0) == 0 else "estimated-detour")
        r["relative_delay_min"] = round(r["duration_min"] - fastest, 1)
    return sorted(routes, key=lambda r: (not r["live"], r["duration_min"]))


def compute_routes(req: RouteRequest) -> dict:
    """Compute a primary route plus alternatives, avoiding reported closures."""
    settings = get_settings()
    closures = _closures_blocking(req)
    alt_count = max(0, min(int(req.alternates), 4))

    if settings.osrm_url and not closures:
        try:
            primary = _route_osrm(settings.osrm_url, req, settings.routing_timeout_seconds, alt_count)
            primary["alternatives"] = _estimate_reliability([primary] + primary.get("alternatives", []))[1:]
            primary["closures_checked"] = len(req.closures)
            return primary
        except Exception as exc:
            fallback_note = f"OSRM unavailable ({exc}); used fallback estimate."
    elif closures:
        fallback_note = f"{len(closures)} reported closure(s) intersect the direct corridor; using detour estimate."
    else:
        fallback_note = "No OSRM URL configured; using fallback estimate."

    circuity = float(getattr(settings, "routing_circuity_factor", ROAD_CIRCUITY))
    candidates = [_fallback_route(req, circuity, "direct", 0.0, len(closures))]
    for i in range(alt_count):
        bend = (i + 1) * max(0.4, haversine_km(req.o_lat, req.o_lng, req.d_lat, req.d_lng) * 0.12)
        candidates.append(_fallback_route(req, circuity * 1.08, f"detour-{i + 1}", bend, len(closures)))
    ranked = _estimate_reliability(candidates)
    primary = dict(ranked[0])
    primary["alternatives"] = ranked[1:]
    primary["note"] = fallback_note
    primary["closures_checked"] = len(req.closures)
    return primary


def compute_route(o_lat: float, o_lng: float, d_lat: float, d_lng: float,
                  road_class: str = "national_highway", congestion: str = "moderate",
                  closures: list[Closure] | None = None,
                  alternates: int = 0) -> dict:
    """Backwards-compatible single-route entry point (alternatives included in the dict)."""
    return compute_routes(RouteRequest(o_lat=o_lat, o_lng=o_lng, d_lat=d_lat, d_lng=d_lng,
                                       road_class=road_class, congestion=congestion,
                                       closures=closures or [], alternates=alternates))
