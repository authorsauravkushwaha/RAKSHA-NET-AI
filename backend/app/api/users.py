from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require_permission
from app.core.database import get_db
from app.core.security import hash_password
from app.models import ConsentRecord, Role, User
from app.schemas import ConsentRequest, UserCreateRequest, UserRolePatch
from app.services import serialize
from app.services.audit import write_audit

router = APIRouter(prefix="/users", tags=["users"])


@router.get("")
def list_users(db: Session = Depends(get_db), user=Depends(require_permission("users:read"))):
    rows = db.query(User).order_by(User.created_at.desc()).all()
    return {"users": [serialize.user(u) for u in rows]}


@router.post("", status_code=201)
def create_user(body: UserCreateRequest, request: Request, db: Session = Depends(get_db),
                user=Depends(require_permission("users:write"))):
    if db.query(User).filter_by(email=body.email.lower()).first():
        raise HTTPException(409, "Email already registered")
    role = db.query(Role).filter_by(name=body.role).first()
    u = User(email=body.email.lower(), full_name=body.full_name,
             hashed_password=hash_password(body.password), role_id=role.id, is_active=True)
    db.add(u)
    write_audit(db, user.id, "users.create", "user", "", {"email": body.email, "role": body.role}, client_ip(request))
    db.commit()
    db.refresh(u)
    return {"user": serialize.user(u)}


@router.patch("/{user_id}/role")
def set_role(user_id: str, body: UserRolePatch, request: Request, db: Session = Depends(get_db),
             user=Depends(require_permission("users:write"))):
    u = db.query(User).filter_by(id=user_id).first()
    if not u:
        raise HTTPException(404, "User not found")
    role = db.query(Role).filter_by(name=body.role).first()
    old_role = u.role.name if u.role else None
    u.role_id = role.id
    write_audit(db, user.id, "users.set_role", "user", u.id,
                {"old_role": old_role, "new_role": body.role}, client_ip(request))
    db.commit()
    db.refresh(u)
    return {"user": serialize.user(u)}


@router.patch("/{user_id}/deactivate")
def deactivate(user_id: str, request: Request, db: Session = Depends(get_db),
               user=Depends(require_permission("users:write"))):
    u = db.query(User).filter_by(id=user_id).first()
    if not u:
        raise HTTPException(404, "User not found")
    if u.id == user.id:
        raise HTTPException(400, "You cannot deactivate your own account")
    u.is_active = False
    write_audit(db, user.id, "users.deactivate", "user", u.id, {}, client_ip(request))
    db.commit()
    return {"user": serialize.user(u)}


@router.get("/me/consent")
def my_consent(db: Session = Depends(get_db), user=Depends(require_permission("profile:read"))):
    """Current consent state per purpose (latest record wins) plus full history."""
    rows = (db.query(ConsentRecord).filter_by(user_id=user.id)
            .order_by(ConsentRecord.created_at.asc()).all())
    current: dict[str, dict] = {}
    for r in rows:
        current[r.purpose] = {"granted": r.granted, "policy_version": r.policy_version,
                              "updated_at": serialize.ts(r.created_at)}
    return {"user_id": user.id, "consent": current,
            "history": [{"purpose": r.purpose, "granted": r.granted,
                         "policy_version": r.policy_version,
                         "created_at": serialize.ts(r.created_at)} for r in rows],
            "note": "Append-only ledger. Withdrawing consent stops future processing; "
                    "it does not erase lawfully processed records."}


@router.post("/me/consent", status_code=201)
def set_consent(body: ConsentRequest, request: Request, db: Session = Depends(get_db),
                user=Depends(require_permission("profile:read"))):
    row = ConsentRecord(user_id=user.id, purpose=body.purpose, granted=body.granted,
                        policy_version=body.policy_version, ip_address=client_ip(request))
    db.add(row)
    write_audit(db, user.id, "users.consent", "user", user.id,
                {"purpose": body.purpose, "granted": body.granted,
                 "policy_version": body.policy_version}, client_ip(request))
    db.commit()
    return {"consent": {"purpose": row.purpose, "granted": row.granted,
                        "policy_version": row.policy_version,
                        "created_at": serialize.ts(row.created_at)}}
