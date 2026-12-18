from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import require_permission
from app.schemas import SimulationStartRequest
from app.services.simulation import simulation_service
from app.core.database import get_db
from sqlalchemy.orm import Session
from app.services.audit import write_audit

router = APIRouter(prefix="/simulation", tags=["simulation"])


@router.post("/start")
def start(body: SimulationStartRequest, db: Session = Depends(get_db),
          user=Depends(require_permission("simulation:run"))):
    try:
        status = simulation_service.start(body.scenario, body.speed)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except RuntimeError as exc:
        raise HTTPException(409, str(exc))
    write_audit(db, user.id, "simulation.start", "simulation", body.scenario,
                {"speed": body.speed})
    db.commit()
    return {"status": status, "mode": "SIMULATION — no real-world devices are affected"}


@router.post("/scenario")
def run_scenario(body: SimulationStartRequest, db: Session = Depends(get_db),
                 user=Depends(require_permission("simulation:run"))):
    """Alias kept for API completeness: start a named scenario."""
    return start(body, db, user)


@router.post("/stop")
def stop(db: Session = Depends(get_db), user=Depends(require_permission("simulation:run"))):
    status = simulation_service.stop()
    write_audit(db, user.id, "simulation.stop", "simulation", "", {})
    db.commit()
    return {"status": status}


@router.post("/reset")
def reset(db: Session = Depends(get_db), user=Depends(require_permission("simulation:run"))):
    try:
        status = simulation_service.reset()
    except PermissionError as exc:
        raise HTTPException(403, str(exc))
    write_audit(db, user.id, "simulation.reset", "simulation", "", {})
    db.commit()
    return {"status": status, "message": "Demo state restored to seed baseline (all data simulated)."}


@router.get("/status")
def status(user=Depends(require_permission("simulation:run"))):
    return {"status": simulation_service.status(),
            "disclaimer": "Simulation mode — events do not represent real crashes, sensors or resources."}
