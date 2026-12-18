"""Global typo-tolerant search."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.services import search as search_service

router = APIRouter(prefix="/search", tags=["search"])


@router.get("")
def search(q: str = Query(min_length=0, max_length=120), limit: int = Query(5, ge=1, le=20),
           db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Returns grouped *related* results. A misspelled query yields the corrected
    suggestion and the closest matches — never a bare 'not found'."""
    return search_service.search_all(q, db, limit=limit)
