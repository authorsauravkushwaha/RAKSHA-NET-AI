"""Offline re-export of the backend deterministic baseline (parity, not a fork)."""
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[2] / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from app.services.risk_engine import (  # noqa: F401
    WEIGHTS, WEIGHT_VERSION, RiskInput, RiskResult, advisory_speed, evaluate_risk, haversine_km,
)
