"""Authentication, RBAC, consent gating and per-user planning context."""
from __future__ import annotations

import hashlib
import secrets
from collections.abc import Callable
from datetime import date, datetime, timezone

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..config import get_settings
from ..db import get_db
from ..services import catalog, rbac
from ..services.constraints import PlanningPolicy, build_policy
from ..services.recommender import Preferences

CONSENT_SCOPES = {
    "terms_and_limits": "I understand NutriCare AI gives general nutrition support, does not diagnose or treat disease, and does not replace my clinician or dietitian.",
    "profile_processing": "Process my food preferences, budget, schedule and cooking setup to personalise suggestions.",
    "health_context": "Process health information I add (allergies, conditions, care-plan restrictions).",
    "food_logs": "Store the meals and habits I log and use them for my feedback and progress.",
    "images": "Store food photos I upload, encrypted, for photo-assisted logging (optional).",
    "clinician_sharing": "Let clinicians or dietitians I link view my profile, logs, progress and safety alerts.",
    "caregiver_sharing": "Let caregivers I link help with meal planning (no access to logs or health notes).",
    "progress_export": "Create progress summaries I choose to export or share.",
}
ROLES = set(rbac.ROLE_PERMISSIONS)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token() -> tuple[str, str]:
    t = "nc_" + secrets.token_urlsafe(32)
    return t, hash_token(t)


def resolve_user(db: Session, authorization: str | None) -> models.User | None:
    """Session token (browser sign-in) first, then long-lived API token. None if invalid/expired/inactive."""
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    digest = hash_token(authorization.split(" ", 1)[1].strip())
    user = None
    session = db.get(models.AuthSession, digest)
    if session is not None:
        expires = session.expires_at if session.expires_at.tzinfo else session.expires_at.replace(tzinfo=timezone.utc)
        if expires > datetime.now(timezone.utc):
            user = db.get(models.User, session.user_id)
    if user is None:
        user = db.scalar(select(models.User).where(models.User.token_hash == digest))
    return user if user is not None and user.is_active else None


def current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> models.User:
    """Authentication: who is calling."""
    if not authorization:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in required", headers={"WWW-Authenticate": "Bearer"})
    user = resolve_user(db, authorization)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired or invalid; please sign in again",
                            headers={"WWW-Authenticate": "Bearer"})
    return user


def require_permission(*permissions: str) -> Callable[..., models.User]:
    """Authorization: caller's role must grant ALL listed permissions (see services/rbac.py)."""
    unknown = [p for p in permissions if p not in rbac.PERMISSIONS]
    if unknown:
        raise ValueError(f"unknown permission(s): {unknown}")

    def dep(user: models.User = Depends(current_user)) -> models.User:
        missing = [p for p in permissions if not rbac.has_permission(user.role, p)]
        if missing:
            raise HTTPException(status.HTTP_403_FORBIDDEN, {"error": "forbidden", "missing_permissions": missing,
                                                             "message": "Your role doesn't allow this action."})
        return user
    dep.required_permissions = permissions  # introspected by the RBAC route-coverage test
    return dep


def has_consent(db: Session, user_id: str, scope: str) -> bool:
    c = db.scalar(select(models.Consent).where(models.Consent.user_id == user_id, models.Consent.scope == scope))
    return bool(c and c.granted)


def ensure_consent(db: Session, user_id: str, *scopes: str) -> None:
    missing = [s for s in scopes if not has_consent(db, user_id, s)]
    if missing:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {"error": "consent_required", "scopes": missing,
                                                         "hint": "PUT /me/consents/{scope} with {\"granted\": true}"})


def consent(*scopes: str) -> Callable[..., models.User]:
    def dep(user: models.User = Depends(require_permission("self:manage")), db: Session = Depends(get_db)) -> models.User:
        ensure_consent(db, user.id, "terms_and_limits", *scopes)
        return user
    return dep


def get_link(db: Session, patient_id: str, member: models.User, scope: str | None = None) -> models.CareTeamLink:
    """Clinician/caregiver access requires an active link granted by the patient + matching consent."""
    link = db.scalar(select(models.CareTeamLink).where(
        models.CareTeamLink.patient_id == patient_id, models.CareTeamLink.member_id == member.id,
        models.CareTeamLink.active.is_(True)))
    patient = db.get(models.User, patient_id)
    if link is None or patient is None or patient.tenant_id != member.tenant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Patient not found or not linked to you")
    needed = "clinician_sharing" if member.role == "clinician" else "caregiver_sharing"
    if not has_consent(db, patient_id, needed):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "The patient has withdrawn sharing consent")
    if scope and scope not in (link.scopes or []):
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"Link does not include scope '{scope}'")
    return link


def get_profile(db: Session, user_id: str) -> models.Profile:
    p = db.get(models.Profile, user_id)
    if p is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Complete your profile first (PUT /me/profile)")
    return p


def planning_context(db: Session, user_id: str, today: date | None = None) -> tuple[PlanningPolicy, Preferences, catalog.CatalogSnapshot, models.Profile]:
    profile = get_profile(db, user_id)
    snap = catalog.get_snapshot(db)
    health_ok = has_consent(db, user_id, "health_context")
    allergies = db.scalars(select(models.Allergy).where(models.Allergy.user_id == user_id)).all() if health_ok else []
    conditions = db.scalars(select(models.HealthCondition).where(models.HealthCondition.user_id == user_id)).all() if health_ok else []
    constraints = db.scalars(select(models.CareConstraint).where(models.CareConstraint.user_id == user_id)).all() if health_ok else []
    policy = build_policy(profile=profile, allergies=allergies, conditions=conditions, constraints=constraints,
                          snapshot=snap, today=today or date.today(), settings=get_settings())
    if not health_ok:
        policy.notice("no_health_consent", "Health details (allergies, conditions) aren't being used because health-context consent is off. Plans may include foods you need to avoid.")
    fb_rows = db.scalars(select(models.MealFeedback).where(models.MealFeedback.user_id == user_id)).all()
    fb: dict[str, list[int]] = {}
    for f in fb_rows:
        fb.setdefault(f.recipe_id, []).append(f.rating)
    disliked: set[str] = set()
    from ..services.constraints import resolve_term  # local import to avoid a cycle at module load
    for term in profile.disliked_foods or []:
        kind, values = resolve_term(term, snap)
        if kind == "foods":
            disliked |= values
    goals = set(profile.goals or [])
    if policy.ignore_weight_goals:
        goals.discard("weight_management")
    prefs = Preferences(
        slots=list(profile.meal_slots or ["breakfast", "lunch", "dinner", "snack"]),
        liked_cuisines=set(profile.liked_cuisines or []), disliked_food_ids=disliked, goals=goals,
        budget_per_day=profile.budget_per_day, max_prep_minutes=profile.max_prep_minutes,
        equipment=set(profile.cooking_equipment or []), feedback={k: sum(v) / len(v) for k, v in fb.items()},
    )
    return policy, prefs, snap, profile
