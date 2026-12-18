"""Shared API dependencies: DB session, current user, permission guards, simple rate limit."""
from __future__ import annotations

import time
from collections import deque

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.roles import has_permission
from app.core.security import decode_token
from app.models import User

bearer = HTTPBearer(auto_error=False)

# Simple in-memory sliding-window rate limiter (per-process). For multi-replica
# production, back this with Redis.
_WINDOW_SECONDS = 60
_MAX_REQUESTS = 240
_hits: dict[str, deque] = {}


def rate_limit(request: Request) -> None:
    key = request.client.host if request.client else "unknown"
    now = time.time()
    dq = _hits.setdefault(key, deque())
    while dq and dq[0] < now - _WINDOW_SECONDS:
        dq.popleft()
    if len(dq) >= _MAX_REQUESTS:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                            detail="Rate limit exceeded — slow down")
    dq.append(now)


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")
    payload = decode_token(creds.credentials, "access")
    if not payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    user = db.query(User).filter_by(id=payload.get("sub")).first()
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found or deactivated")
    return user


def require_permission(permission: str):
    def _guard(user: User = Depends(get_current_user)) -> User:
        role = user.role.name if user.role else ""
        if not has_permission(role, permission):
            raise HTTPException(status.HTTP_403_FORBIDDEN,
                                f"Role {role or 'UNKNOWN'} lacks permission '{permission}'")
        return user
    return _guard


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "")
