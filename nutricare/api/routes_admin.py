"""Curated catalog management (curator) and administration (admin)."""
from __future__ import annotations

import secrets
from collections import Counter
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db
from ..schemas import FoodIn, RecipeIn, StaffCreateIn, UserUpdateIn
from ..services import auth, catalog, privacy, rbac
from ..services.catalog import food_to_dict, recipe_to_dict
from .deps import new_token, require_permission

router = APIRouter()

# ================================================================ catalog
cat = APIRouter(prefix="/catalog", tags=["catalog"])
CatalogReader = require_permission("catalog:read")
CatalogWriter = require_permission("catalog:write")
CatalogApprover = require_permission("catalog:approve")


@cat.get("/foods")
def list_foods(include_drafts: bool = False, user: models.User = Depends(CatalogReader), db: Session = Depends(get_db)):
    q = select(models.FoodItem)
    if not (include_drafts and (rbac.has_permission(user.role, "catalog:write") or rbac.has_permission(user.role, "catalog:approve"))):
        q = q.where(models.FoodItem.status == "approved")
    return [food_to_dict(f) for f in db.scalars(q.order_by(models.FoodItem.id))]


@cat.get("/recipes")
def list_recipes(user: models.User = Depends(CatalogReader), db: Session = Depends(get_db)):
    snap = catalog.get_snapshot(db)
    from ..services.nutrition import display
    return [{"id": r.id, "version": r.version, "name": r.name, "meal_types": r.meal_types, "prep_minutes": r.prep_minutes,
             "equipment": r.equipment, "cultural_tags": r.cultural_tags, "allergens": sorted(r.allergens),
             "nutrients_estimate": display(r.nutrients), "data_coverage": r.coverage, "cost_estimate": r.cost}
            for r in sorted(snap.recipes.values(), key=lambda r: r.name)]


def _revision(db: Session, etype: str, eid: str, version: int, snap: dict, user: models.User) -> None:
    db.add(models.CatalogRevision(entity_type=etype, entity_id=eid, version=version, snapshot=snap, changed_by=user.id))


@cat.put("/foods/{food_id}")
def upsert_food(food_id: str, body: FoodIn, user: models.User = Depends(CatalogWriter), db: Session = Depends(get_db)):
    """Create or edit a food. Every change creates a new version in *draft* status until approved."""
    if body.id != food_id:
        raise HTTPException(422, "id mismatch")
    f = db.get(models.FoodItem, food_id)
    data = body.model_dump()
    if f is None:
        f = models.FoodItem(**data, version=1, status="draft", updated_by=user.id)
        db.add(f)
    else:
        for k, v in data.items():
            setattr(f, k, v)
        f.version += 1
        f.status = "draft"
        f.updated_by = user.id
    db.flush()
    _revision(db, "food", f.id, f.version, food_to_dict(f), user)
    privacy.audit(db, user, "food_saved", "food_item", f.id, version=f.version)
    db.commit()
    catalog.invalidate()
    return food_to_dict(f)


@cat.put("/recipes/{recipe_id}")
def upsert_recipe(recipe_id: str, body: RecipeIn, user: models.User = Depends(CatalogWriter), db: Session = Depends(get_db)):
    if body.id != recipe_id:
        raise HTTPException(422, "id mismatch")
    ingredients = []
    for it in body.ingredients:
        if not it.food_id or db.get(models.FoodItem, it.food_id) is None:
            raise HTTPException(422, f"Ingredient must be an existing food_id: {it.food_id or it.recipe_id}")
        ingredients.append({"food_id": it.food_id, "servings": it.servings})
    data = body.model_dump()
    data["ingredients"] = ingredients
    r = db.get(models.Recipe, recipe_id)
    if r is None:
        r = models.Recipe(**data, version=1, status="draft", updated_by=user.id)
        db.add(r)
    else:
        for k, v in data.items():
            setattr(r, k, v)
        r.version += 1
        r.status = "draft"
        r.updated_by = user.id
    db.flush()
    _revision(db, "recipe", r.id, r.version, recipe_to_dict(r), user)
    privacy.audit(db, user, "recipe_saved", "recipe", r.id, version=r.version)
    db.commit()
    catalog.invalidate()
    return recipe_to_dict(r)


@cat.post("/{entity}/{eid}/status")
def set_status(entity: str, eid: str, status: str, user: models.User = Depends(CatalogApprover), db: Session = Depends(get_db)):
    model = {"foods": models.FoodItem, "recipes": models.Recipe}.get(entity)
    if model is None or status not in ("approved", "retired", "draft"):
        raise HTTPException(422, "entity must be foods|recipes and status approved|retired|draft")
    obj = db.get(model, eid)
    if obj is None:
        raise HTTPException(404, "Not found")
    if status == "approved" and obj.updated_by == user.id:
        # Four-eyes principle: the curator who last edited an item can't approve it.
        raise HTTPException(403, "A different curator must approve this change")
    obj.status = status
    privacy.audit(db, user, f"catalog_{status}", entity, eid, version=obj.version)
    db.commit()
    catalog.invalidate()
    return {"id": eid, "status": status, "version": obj.version}


@cat.get("/{entity}/{eid}/revisions")
def revisions(entity: str, eid: str, user: models.User = Depends(CatalogApprover), db: Session = Depends(get_db)):
    etype = {"foods": "food", "recipes": "recipe"}.get(entity, entity)
    return [{"version": r.version, "changed_by": r.changed_by, "changed_at": r.changed_at.isoformat(), "snapshot": r.snapshot}
            for r in db.scalars(select(models.CatalogRevision).where(models.CatalogRevision.entity_type == etype,
                                                                     models.CatalogRevision.entity_id == eid).order_by(models.CatalogRevision.version))]


# ================================================================ admin
adm = APIRouter(prefix="/admin", tags=["admin"])
UserManager = require_permission("users:manage")
AuditReader = require_permission("audit:read")
MetricsReader = require_permission("metrics:read")


def _aware(dt):
    return dt.replace(tzinfo=timezone.utc) if dt is not None and dt.tzinfo is None else dt


def user_out(u: models.User) -> dict:
    now = datetime.now(timezone.utc)
    return {
        "id": u.id, "display_name": u.display_name, "email": u.email, "role": u.role,
        "role_label": rbac.ROLE_LABELS.get(u.role, u.role), "is_active": u.is_active,
        "locked": bool(_aware(u.locked_until) and _aware(u.locked_until) > now),
        "created_at": u.created_at.isoformat(), "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
    }


def _temp_password() -> str:
    return f"Nc-{secrets.token_urlsafe(6)}-{secrets.randbelow(90) + 10}"


def _tenant_user(db: Session, uid: str, admin: models.User) -> models.User:
    u = db.get(models.User, uid)
    if u is None or u.tenant_id != admin.tenant_id:  # tenant isolation
        raise HTTPException(404, "User not found")
    return u


@adm.get("/roles")
def roles(_: models.User = Depends(UserManager)):
    return rbac.matrix()


@adm.get("/users")
def list_users(role: str | None = None, q: str | None = None, status: str | None = None,
               user: models.User = Depends(UserManager), db: Session = Depends(get_db)):
    stmt = select(models.User).where(models.User.tenant_id == user.tenant_id)
    if role:
        stmt = stmt.where(models.User.role == role)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(models.User.display_name).like(like), func.lower(models.User.email).like(like)))
    rows = [user_out(u) for u in db.scalars(stmt.order_by(models.User.created_at.desc()))]
    if status == "active":
        rows = [r for r in rows if r["is_active"] and not r["locked"]]
    elif status == "inactive":
        rows = [r for r in rows if not r["is_active"]]
    elif status == "locked":
        rows = [r for r in rows if r["locked"]]
    privacy.audit(db, user, "users_listed", "user", None, filters={"role": role, "q": bool(q), "status": status})
    db.commit()
    return rows


@adm.post("/users", status_code=201)
def create_staff(body: StaffCreateIn, user: models.User = Depends(UserManager), db: Session = Depends(get_db)):
    if db.scalar(select(models.User).where(models.User.email == body.email)):
        raise HTTPException(409, "A user with this email already exists")
    password = body.password or _temp_password()
    token, h = new_token()
    u = models.User(tenant_id=user.tenant_id, role=body.role, display_name=body.display_name, email=body.email,
                    password_hash=auth.hash_password(password), token_hash=h, failed_logins=0,
                    password_changed_at=datetime.now(timezone.utc))
    db.add(u)
    db.flush()
    privacy.audit(db, user, "staff_created", "user", u.id, u.id, role=body.role)
    db.commit()
    out = user_out(u)
    out.update({"api_token": token, "temporary_password": None if body.password else password,
                "note": "Share credentials securely. The API token and temporary password are shown only once."})
    return out


@adm.patch("/users/{uid}")
def update_user(uid: str, body: UserUpdateIn, user: models.User = Depends(UserManager), db: Session = Depends(get_db)):
    u = _tenant_user(db, uid, user)
    changes = body.model_dump(exclude_none=True)
    if u.id == user.id and ("role" in changes or changes.get("is_active") is False):
        raise HTTPException(422, "You can't change your own role or deactivate yourself.")
    if "role" in changes and u.role == "user":
        raise HTTPException(422, "Patient accounts can't be converted to staff roles.")
    if u.role == "admin" and (changes.get("role", "admin") != "admin" or changes.get("is_active") is False):
        active_admins = db.scalar(select(func.count()).select_from(models.User).where(
            models.User.tenant_id == user.tenant_id, models.User.role == "admin", models.User.is_active.is_(True)))
        if active_admins <= 1:
            raise HTTPException(422, "The organisation must keep at least one active administrator.")
    before = {k: getattr(u, k) for k in changes}
    for k, v in changes.items():
        setattr(u, k, v)
    if changes.get("is_active") is False or "role" in changes:
        db.execute(delete(models.AuthSession).where(models.AuthSession.user_id == u.id))  # force re-authentication
    privacy.audit(db, user, "user_updated", "user", u.id, u.id, before=before, after=changes)
    db.commit()
    return user_out(u)


@adm.post("/users/{uid}/reset-password")
def reset_password(uid: str, user: models.User = Depends(UserManager), db: Session = Depends(get_db)):
    u = _tenant_user(db, uid, user)
    password = _temp_password()
    u.password_hash, u.password_changed_at = auth.hash_password(password), datetime.now(timezone.utc)
    u.failed_logins, u.locked_until = 0, None
    n = db.execute(delete(models.AuthSession).where(models.AuthSession.user_id == u.id)).rowcount
    privacy.audit(db, user, "password_reset_by_admin", "user", u.id, u.id, sessions_ended=n)
    db.commit()
    return {"user_id": u.id, "temporary_password": password, "note": "Shown once. Ask the user to change it after signing in."}


@adm.post("/users/{uid}/unlock")
def unlock(uid: str, user: models.User = Depends(UserManager), db: Session = Depends(get_db)):
    u = _tenant_user(db, uid, user)
    u.failed_logins, u.locked_until = 0, None
    privacy.audit(db, user, "account_unlocked", "user", u.id, u.id)
    db.commit()
    return user_out(u)


@adm.post("/users/{uid}/deactivate")
def deactivate(uid: str, user: models.User = Depends(UserManager), db: Session = Depends(get_db)):
    return update_user(uid, UserUpdateIn(is_active=False), user, db)


@adm.get("/audit")
def audit_log(limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0), actor_id: str | None = None,
              action: str | None = None, subject_user_id: str | None = None, kind: str | None = None,
              since: str | None = None, user: models.User = Depends(AuditReader), db: Session = Depends(get_db)):
    """kind=events (domain events) | requests (every API call) | security (auth events) | all"""
    stmt = select(models.AuditLog).where(models.AuditLog.tenant_id == user.tenant_id)
    if actor_id:
        stmt = stmt.where(models.AuditLog.actor_id == actor_id)
    if subject_user_id:
        stmt = stmt.where(models.AuditLog.subject_user_id == subject_user_id)
    if action:
        stmt = stmt.where(models.AuditLog.action.like(f"%{action}%"))
    if kind == "requests":
        stmt = stmt.where(models.AuditLog.action == "api_request")
    elif kind == "events":
        stmt = stmt.where(models.AuditLog.action != "api_request")
    elif kind == "security":
        stmt = stmt.where(models.AuditLog.action.in_(SECURITY_ACTIONS))
    if since:
        try:
            stmt = stmt.where(models.AuditLog.created_at >= datetime.fromisoformat(since))
        except ValueError:
            raise HTTPException(422, "since must be an ISO date or datetime")
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(models.AuditLog.id.desc()).offset(offset).limit(limit)).all()
    names = {u.id: u.display_name for u in db.scalars(select(models.User).where(
        models.User.id.in_({r.actor_id for r in rows if r.actor_id} | {r.subject_user_id for r in rows if r.subject_user_id})))}
    return {"total": total, "offset": offset, "limit": limit, "items": [{
        "id": a.id, "actor_id": a.actor_id, "actor_name": names.get(a.actor_id), "actor_role": a.actor_role, "action": a.action,
        "resource_type": a.resource_type, "resource_id": a.resource_id, "subject_user_id": a.subject_user_id,
        "subject_name": names.get(a.subject_user_id), "detail": a.detail, "ip": a.ip, "status_code": a.status_code,
        "created_at": a.created_at.isoformat()} for a in rows]}


SECURITY_ACTIONS = ["login", "login_failed", "account_locked", "login_blocked_locked", "login_blocked_inactive", "logout",
                    "logout_all_sessions", "password_changed", "password_change_failed", "password_reset_by_admin",
                    "account_unlocked", "user_updated", "staff_created", "account_registered", "user_deleted", "forbidden"]


@adm.get("/overview")
def overview(user: models.User = Depends(MetricsReader), db: Session = Depends(get_db)):
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    users = db.scalars(select(models.User).where(models.User.tenant_id == user.tenant_id)).all()
    ids = [u.id for u in users]

    def count(action: str) -> int:
        return db.scalar(select(func.count()).select_from(models.AuditLog).where(
            models.AuditLog.tenant_id == user.tenant_id, models.AuditLog.action == action, models.AuditLog.created_at >= since)) or 0

    failed = db.scalar(select(func.count()).select_from(models.AuditLog).where(
        models.AuditLog.action == "login_failed", models.AuditLog.created_at >= since,
        or_(models.AuditLog.subject_user_id.in_(ids), models.AuditLog.subject_user_id.is_(None)))) or 0
    events = db.scalars(select(models.SafetyEvent).where(models.SafetyEvent.user_id.in_(ids))).all()
    now = datetime.now(timezone.utc)
    return {
        "users_by_role": dict(Counter(u.role for u in users)),
        "active_users": sum(1 for u in users if u.is_active),
        "locked_accounts": sum(1 for u in users if _aware(u.locked_until) and _aware(u.locked_until) > now),
        "active_sessions": db.scalar(select(func.count()).select_from(models.AuthSession).where(
            models.AuthSession.user_id.in_(ids), models.AuthSession.expires_at > now)) or 0,
        "last_24h": {"logins": count("login"), "failed_logins": failed, "registrations": count("account_registered"),
                     "api_requests": count("api_request"), "forbidden": count("forbidden"),
                     "plans_generated": count("plan_generated")},
        "safety": {"open": sum(1 for e in events if e.status == "open"),
                   "open_critical": sum(1 for e in events if e.status == "open" and e.severity == "critical"),
                   "by_category": dict(Counter(e.category for e in events))},
    }


@adm.get("/safety-metrics")
def safety_metrics(user: models.User = Depends(MetricsReader), db: Session = Depends(get_db)):
    """Aggregate safety-rule telemetry (no free text) for monitoring (PRD §10)."""
    tenant_users = select(models.User.id).where(models.User.tenant_id == user.tenant_id)
    events = db.scalars(select(models.SafetyEvent).where(models.SafetyEvent.user_id.in_(tenant_users))).all()
    plans = db.scalars(select(models.MealPlan).where(models.MealPlan.user_id.in_(tenant_users))).all()
    return {
        "events_by_category": dict(Counter(e.category for e in events)),
        "events_by_rule": dict(Counter(f"{e.rule_id}@{e.rule_version}" for e in events)),
        "open_critical": sum(1 for e in events if e.severity == "critical" and e.status == "open"),
        "plans_generated": len(plans),
        "plans_failed_validation": sum(1 for e in events if e.category == "constraint_violation_blocked"),
        "llm_rationale_sources": dict(Counter(p.rationale_source.split(" ")[0] for p in plans)),
    }


@adm.post("/retention/run")
def run_retention(user: models.User = Depends(require_permission("retention:run")), db: Session = Depends(get_db)):
    removed = privacy.purge_expired(db)
    privacy.audit(db, user, "retention_run", "log_entry", None, removed=removed)
    db.commit()
    return {"log_entries_removed": removed}
