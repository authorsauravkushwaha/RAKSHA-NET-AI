"""Trajectory conflict metrics — TTC (same-path closing) and PET (crossing paths).
Parity with backend/app/services/near_miss.py is intentional; keep both in sync."""
import math


def ttc_seconds(distance_m: float, closing_speed_kmh: float) -> float | None:
    v = closing_speed_kmh / 3.6
    if v <= 0.5 or distance_m < 0:
        return None
    return distance_m / v


def pet_seconds(lat_a: float, lng_a: float, lat_b: float, lng_b: float,
                lat_conflict: float, lng_conflict: float,
                speed_a_kmh: float, speed_b_kmh: float) -> float | None:
    def hav(la1, ln1, la2, ln2):
        r = 6371000.0
        p1, p2 = math.radians(la1), math.radians(la2)
        dphi = math.radians(la2 - la1); dlmb = math.radians(ln2 - ln1)
        a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
        return 2 * r * math.asin(math.sqrt(a))
    va, vb = max(speed_a_kmh / 3.6, 0.5), max(speed_b_kmh / 3.6, 0.5)
    return abs(hav(lat_a, lng_a, lat_conflict, lng_conflict) / va - hav(lat_b, lng_b, lat_conflict, lng_conflict) / vb)
