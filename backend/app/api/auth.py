from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import client_ip, get_current_user, rate_limit
from app.core.database import get_db
from app.core.roles import ROLE_PERMISSIONS
from app.core.security import create_access_token, create_refresh_token, decode_token, hash_password, verify_password
from app.models import Role, User
from app.schemas import LoginRequest, RefreshRequest, RegisterRequest
from app.services import serialize
from app.services.audit import write_audit

router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(rate_limit)])


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    """Public self-registration always creates a DRIVER account (least privilege).
    Elevated roles are granted by SYSTEM_ADMIN via /users."""
    if db.query(User).filter_by(email=body.email.lower()).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    role = db.query(Role).filter_by(name="DRIVER").first()
    user = User(email=body.email.lower(), full_name=body.full_name,
                hashed_password=hash_password(body.password), role_id=role.id,
                phone=body.phone, is_active=True)
    db.add(user)
    db.flush()
    write_audit(db, user.id, "auth.register", "user", user.id, {"role": "DRIVER"}, client_ip(request))
    db.commit()
    return {"message": "Registered as DRIVER. An administrator can elevate your role.", "user": serialize.user(user)}


@router.post("/login")
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter_by(email=body.email.lower()).first()
    if not user or not verify_password(body.password, user.hashed_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account deactivated")
    user.last_login = datetime.now(timezone.utc)
    write_audit(db, user.id, "auth.login", "user", user.id, {}, client_ip(request))
    db.commit()
    role = user.role.name if user.role else "DRIVER"
    return {
        "access_token": create_access_token(user.id, {"role": role, "email": user.email}),
        "refresh_token": create_refresh_token(user.id),
        "token_type": "bearer",
        "user": serialize.user(user),
    }


@router.post("/refresh")
def refresh(body: RefreshRequest, db: Session = Depends(get_db)):
    payload = decode_token(body.refresh_token, "refresh")
    if not payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired refresh token")
    user = db.query(User).filter_by(id=payload.get("sub")).first()
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found or deactivated")
    role = user.role.name if user.role else "DRIVER"
    return {"access_token": create_access_token(user.id, {"role": role, "email": user.email}),
            "token_type": "bearer"}


@router.post("/logout")
def logout(request: Request, user=Depends(get_current_user), db: Session = Depends(get_db)):
    # Stateless JWT: client discards tokens. We record the event for audit.
    write_audit(db, user.id, "auth.logout", "user", user.id, {}, client_ip(request))
    db.commit()
    return {"message": "Logged out. Discard tokens on the client."}


@router.get("/me")
def me(user=Depends(get_current_user)):
    role = user.role.name if user.role else "DRIVER"
    return {"user": serialize.user(user), "permissions": sorted(ROLE_PERMISSIONS.get(role, set()))}
