from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import account_enabled, bearer, client_ip, get_current_user, rate_limit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.roles import ROLE_PERMISSIONS
from app.core.security import create_access_token, create_refresh_token, decode_token, hash_password, verify_password
from app.models import Role, User
from app.schemas import LoginRequest, OtpRequestBody, OtpVerifyBody, RefreshRequest, RegisterRequest
from app.services import otp as otp_service
from app.services import serialize
from app.services import sessions as session_service
from app.services.audit import write_audit

router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(rate_limit)])


REFRESH_COOKIE = "raksha_refresh"


def _set_refresh_cookie(response: Response, token: str) -> None:
    """Refresh tokens live in an httpOnly cookie so XSS cannot read them.

    The access token is returned in the body and kept in memory by the SPA; it is
    never written to localStorage. Scoped to the auth path so it is not sent to
    ordinary API routes.
    """
    settings = get_settings()
    response.set_cookie(
        key=REFRESH_COOKIE, value=token,
        max_age=settings.refresh_token_days * 86400,
        httponly=True, secure=settings.is_production, samesite="strict",
        path="/api/v1/auth")


def _issue_token_pair(user: User, response: Response | None = None) -> dict:
    role = user.role.name if user.role else "DRIVER"
    access = create_access_token(user.id, {"role": role, "email": user.email})
    refresh = create_refresh_token(user.id)
    settings = get_settings()
    refresh_payload = decode_token(refresh, "refresh") or {}
    session_service.register_session(user.id, refresh_payload.get("jti", ""),
                                     settings.refresh_token_days * 86400)
    if response is not None:
        _set_refresh_cookie(response, refresh)
    return {"access_token": access,
            "refresh_token_set": True,
            "refresh_transport": "httpOnly cookie (not readable by JavaScript)",
            "token_type": "bearer", "user": serialize.user(user)}


@router.post("/otp/request")
def otp_request(body: OtpRequestBody):
    """Start passwordless login. OTP lives ONLY in Redis (hashed, TTL ≤ 5 min)."""
    try:
        return otp_service.request_otp(body.target, body.purpose)
    except otp_service.OTPError as exc:
        raise HTTPException(exc.status_code, exc.message)


@router.post("/otp/verify")
def otp_verify(body: OtpVerifyBody, request: Request, response: Response,
               db: Session = Depends(get_db)):
    try:
        otp_service.verify_otp(body.target, body.code, body.purpose)
    except otp_service.OTPError as exc:
        raise HTTPException(exc.status_code, exc.message)
    target = body.target
    # Never attach a verified phone to a password account that claimed it during signup.
    # Use a dedicated internal identity; short display suffixes are not unique.
    handle = "driver-" + target[-4:]
    identity = hashlib.sha256(target.encode()).hexdigest()
    email = f"{identity}@phone.raksha-net.invalid"
    user = db.query(User).filter_by(email=email).first()
    if user is None:
        role = db.query(Role).filter_by(name="DRIVER").first()
        user = User(email=email, full_name=handle.title(),
                    hashed_password=hash_password(secrets.token_urlsafe(24)),
                    role_id=role.id, phone=target, is_active=True)
        db.add(user)
        db.flush()
        write_audit(db, user.id, "auth.otp_signup", "user", user.id, {"via": body.purpose}, client_ip(request))
    if not account_enabled(user) or user.role.name != "DRIVER" or user.phone != target:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Phone sign-in is available only for driver accounts")
    user.last_login = datetime.now(timezone.utc)
    write_audit(db, user.id, "auth.otp_login", "user", user.id, {}, client_ip(request))
    db.commit()
    return _issue_token_pair(user, response)


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    """Public self-registration always creates a DRIVER account (least privilege).
    Elevated roles are granted by SYSTEM_ADMIN via /users."""
    if body.email.lower().endswith(("@phone.raksha-net.invalid", "@raksha-net.demo")):
        raise HTTPException(422, "Email domain is reserved")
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
def login(body: LoginRequest, request: Request, response: Response,
          db: Session = Depends(get_db)):
    user = db.query(User).filter_by(email=body.email.lower()).first()
    if not account_enabled(user) or not verify_password(body.password, user.hashed_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account deactivated")
    user.last_login = datetime.now(timezone.utc)
    write_audit(db, user.id, "auth.login", "user", user.id, {}, client_ip(request))
    db.commit()
    return _issue_token_pair(user, response)


@router.post("/refresh")
def refresh(request: Request, response: Response,
            body: RefreshRequest | None = None, db: Session = Depends(get_db)):
    # Cookie first (browser); explicit body token kept for non-browser clients.
    presented = (body.refresh_token if body else "") or request.cookies.get(REFRESH_COOKIE, "")
    if not presented:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "No refresh token presented")
    payload = decode_token(presented, "refresh")
    if not payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired refresh token")
    user = db.query(User).filter_by(id=payload.get("sub")).first()
    if not account_enabled(user):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found or deactivated")
    jti = payload.get("jti")
    if not session_service.is_refresh_live(user.id, jti):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session revoked — sign in again")
    # rotation: kill the presented refresh, issue a fresh pair
    session_service.revoke_refresh(user.id, jti)
    role = user.role.name if user.role else "DRIVER"
    access = create_access_token(user.id, {"role": role, "email": user.email})
    new_refresh = create_refresh_token(user.id)
    new_payload = decode_token(new_refresh, "refresh") or {}
    settings = get_settings()
    session_service.register_session(user.id, new_payload.get("jti", ""), settings.refresh_token_days * 86400)
    _set_refresh_cookie(response, new_refresh)
    return {"access_token": access, "refresh_token_set": True,
            "refresh_transport": "httpOnly cookie", "token_type": "bearer"}


@router.post("/logout")
def logout(request: Request, response: Response, creds=Depends(bearer),
           user=Depends(get_current_user), db: Session = Depends(get_db)):
    access_payload = decode_token(creds.credentials, "access") if creds else {}
    session_service.revoke_access((access_payload or {}).get("jti"), (access_payload or {}).get("exp"))
    # Revoke the cookie-held refresh token, then clear the cookie.
    refresh_token = request.cookies.get(REFRESH_COOKIE) or request.headers.get("x-refresh-token")
    if refresh_token:
        rp = decode_token(refresh_token, "refresh")
        if rp:
            session_service.revoke_refresh(user.id, rp.get("jti"))
    write_audit(db, user.id, "auth.logout", "user", user.id, {}, client_ip(request))
    db.commit()
    response.delete_cookie(REFRESH_COOKIE, path="/api/v1/auth")
    return {"message": "Logged out. Session revoked server-side."}


@router.post("/logout-all")
def logout_all(request: Request, user=Depends(get_current_user), db: Session = Depends(get_db)):
    revoked = session_service.revoke_all_sessions(user.id)
    write_audit(db, user.id, "auth.logout_all", "user", user.id, {"sessions_revoked": revoked}, client_ip(request))
    db.commit()
    return {"message": f"All {revoked} refresh session(s) revoked. Access tokens expire naturally."}


@router.get("/me")
def me(user=Depends(get_current_user)):
    role = user.role.name if user.role else "DRIVER"
    return {"user": serialize.user(user), "permissions": sorted(ROLE_PERMISSIONS.get(role, set()))}
