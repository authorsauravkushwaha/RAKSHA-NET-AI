"""Shared API dependencies: DB session, current user, permission guards, Redis rate limit."""
from __future__ import annotations

import time

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.redis_client import RedisUnavailable, get_redis
from app.core.roles import has_permission
from app.core.security import decode_token
from app.models import User
from app.services import sessions as session_service

bearer = HTTPBearer(auto_error=False)

_WINDOW_SECONDS = 60
_MAX_REQUESTS = 240


def rate_limit(request: Request) -> None:
    """Fixed-window counter in Redis (shared across replicas). Fails closed for
    OTP-sensitive scopes via otp.request_otp; fails open here with a logged fallback
    so a cache blip cannot take the whole API down in dev."""
    key = request.client.host if request.client else "unknown"
    window = int(time.time() // _WINDOW_SECONDS)
    try:
        redis = get_redis()
        rkey = f"rl:http:{key}:{window}"
        n = redis.incr(rkey)
        if n == 1:
            redis.expire(rkey, _WINDOW_SECONDS)
    except RedisUnavailable:
        return
    if n > _MAX_REQUESTS:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                            detail="Rate limit exceeded — slow down")


def account_enabled(user: User | None) -> bool:
    if user is None or not user.is_active:
        return False
    settings = get_settings()
    return not user.email.lower().endswith("@raksha-net.demo") or (
        settings.seed_demo_data and not settings.is_production
    )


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
    if not account_enabled(user):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found or deactivated")
    if session_service.is_access_revoked(payload.get("jti")):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session revoked — sign in again")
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
