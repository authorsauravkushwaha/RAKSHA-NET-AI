#!/usr/bin/env python3
"""Apply (or re-apply) the idempotent demo seed."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.services.seed import seed_all  # noqa: E402

Base.metadata.create_all(bind=engine)
db = SessionLocal()
try:
    seed_all(db)
    print("Seed baseline applied. Demo accounts: see README (simulation only).")
finally:
    db.close()
