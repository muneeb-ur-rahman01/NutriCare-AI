"""Authentication: self-registration (patients), sign-in with lockout, sessions, password management."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import models
from ..config import get_settings
from ..db import get_db
from ..schemas import ChangePasswordIn, LoginIn, RegisterIn
from ..services import auth, privacy, rbac
from .deps import CONSENT_SCOPES, current_user, new_token

router = APIRouter(prefix="/auth", tags=["authentication"])

MAX_FAILED_LOGINS = 5
LOCKOUT_MINUTES = 15


def _aware(dt: datetime | None) -> datetime | None:
    return dt.replace(tzinfo=timezone.utc) if dt is not None and dt.tzinfo is None else dt


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("/register", status_code=201)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    """Patients create their own account. No session is issued: the user signs in afterwards.
    Staff accounts (clinician, caregiver, curator, admin) can only be created by an administrator."""
    tenant = db.get(models.Tenant, body.tenant_id) if body.tenant_id else db.scalar(select(models.Tenant).order_by(models.Tenant.created_at))
    if tenant is None:
        raise HTTPException(404, "Organisation not found")
    if db.scalar(select(models.User).where(models.User.email == body.email)):
        raise HTTPException(409, "An account with this email already exists. Try signing in.")
    unknown = set(body.consents) - CONSENT_SCOPES.keys()
    if unknown:
        raise HTTPException(422, f"Unknown consent scopes: {sorted(unknown)}")
    missing = {"terms_and_limits", "profile_processing"} - set(body.consents)
    if missing:
        raise HTTPException(422, f"Please accept the required items: {sorted(missing)}")
    _, api_hash = new_token()  # random, never revealed: patients authenticate with sessions only
    now = datetime.now(timezone.utc)
    user = models.User(tenant_id=tenant.id, role="user", display_name=body.display_name, email=body.email,
                       password_hash=auth.hash_password(body.password), token_hash=api_hash,
                       failed_logins=0, password_changed_at=now)
    db.add(user)
    db.flush()
    for scope in body.consents:
        db.add(models.Consent(user_id=user.id, scope=scope, granted=True, notice_version=get_settings().notice_version))
        privacy.audit(db, user, "consent_granted", "consent", scope, user.id)
    privacy.audit(db, user, "account_registered", "user", user.id, user.id, ip=_client_ip(request))
    db.commit()
    return {"user_id": user.id, "email": user.email, "message": "Account created. Please sign in."}


@router.post("/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    user = db.scalar(select(models.User).where(models.User.email == email))
    now = datetime.now(timezone.utc)
    if user is not None and _aware(user.locked_until) and _aware(user.locked_until) > now:
        mins = max(1, int((_aware(user.locked_until) - now).total_seconds() // 60) + 1)
        privacy.audit(db, None, "login_blocked_locked", "user", user.id, user.id, ip=_client_ip(request))
        db.commit()
        raise HTTPException(423, f"Too many failed attempts. Your account is locked; try again in {mins} minute{'s' if mins != 1 else ''}.")
    ok = auth.verify_password(body.password, user.password_hash if user else auth.DUMMY_HASH)
    if not user or not ok:
        if user is not None:
            user.failed_logins = (user.failed_logins or 0) + 1
            if user.failed_logins >= MAX_FAILED_LOGINS:
                user.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
                user.failed_logins = 0
                privacy.audit(db, None, "account_locked", "user", user.id, user.id, ip=_client_ip(request))
        privacy.audit(db, None, "login_failed", "user", user.id if user else None, user.id if user else None,
                      ip=_client_ip(request), email_known=user is not None)
        db.commit()
        raise HTTPException(401, "Email or password is incorrect.")
    if not user.is_active:
        privacy.audit(db, None, "login_blocked_inactive", "user", user.id, user.id, ip=_client_ip(request))
        db.commit()
        raise HTTPException(403, "This account has been deactivated. Contact your administrator.")
    user.failed_logins, user.locked_until, user.last_login_at = 0, None, now
    token, expires = auth.create_session(db, user)
    privacy.audit(db, user, "login", "user", user.id, user.id, ip=_client_ip(request))
    db.commit()
    return {"user_id": user.id, "token": token, "expires_at": expires.isoformat(), "display_name": user.display_name,
            "role": user.role, "permissions": sorted(rbac.permissions_for(user.role))}


def _bearer(authorization: str | None) -> str:
    return auth.token_digest(authorization.split(" ", 1)[1].strip()) if authorization else ""


@router.post("/logout", status_code=204)
def logout(authorization: str | None = Header(default=None), user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    s = db.get(models.AuthSession, _bearer(authorization))
    if s is not None:
        db.delete(s)
    privacy.audit(db, user, "logout", "user", user.id, user.id)
    db.commit()


@router.post("/logout-all")
def logout_all(user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    n = db.execute(delete(models.AuthSession).where(models.AuthSession.user_id == user.id)).rowcount
    privacy.audit(db, user, "logout_all_sessions", "user", user.id, user.id, sessions=n)
    db.commit()
    return {"sessions_ended": n}


@router.post("/change-password")
def change_password(body: ChangePasswordIn, authorization: str | None = Header(default=None),
                    user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    if not auth.verify_password(body.current_password, user.password_hash):
        privacy.audit(db, user, "password_change_failed", "user", user.id, user.id)
        db.commit()
        raise HTTPException(400, "Your current password is incorrect.")
    if body.current_password == body.new_password:
        raise HTTPException(422, "Choose a password different from your current one.")
    user.password_hash = auth.hash_password(body.new_password)
    user.password_changed_at = datetime.now(timezone.utc)
    # Revoke every other session; keep the one making this request.
    n = db.execute(delete(models.AuthSession).where(models.AuthSession.user_id == user.id,
                                                    models.AuthSession.token_hash != _bearer(authorization))).rowcount
    privacy.audit(db, user, "password_changed", "user", user.id, user.id, other_sessions_ended=n)
    db.commit()
    return {"changed": True, "other_sessions_ended": n}


@router.get("/sessions")
def my_sessions(user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(models.AuthSession).where(models.AuthSession.user_id == user.id).order_by(models.AuthSession.created_at.desc()))
    return [{"created_at": s.created_at.isoformat(), "expires_at": s.expires_at.isoformat()} for s in rows]


@router.get("/rbac")
def rbac_matrix():
    """Public description of roles and permissions (no user data)."""
    return rbac.matrix()
