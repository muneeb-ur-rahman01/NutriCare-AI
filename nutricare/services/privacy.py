"""Audit logging, data export, deletion and retention (PRD §9)."""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import models

# Every table holding personal data, in deletion order (children first).
USER_TABLES = [
    models.LogEntry, models.MealFeedback, models.MealPlan, models.Reminder, models.ProgressExport,
    models.SafetyEvent, models.CareConstraint, models.HealthCondition, models.Allergy, models.Consent,
]


def audit(db: Session, actor: models.User | None, action: str, resource_type: str, resource_id: str | None = None,
          subject_user_id: str | None = None, ip: str | None = None, **detail) -> None:
    """Append a domain event to the tamper-evident-by-policy audit log (append-only; no update/delete API)."""
    tenant_id = actor.tenant_id if actor else None
    if tenant_id is None and subject_user_id:
        subject = db.get(models.User, subject_user_id)
        tenant_id = subject.tenant_id if subject else None
    db.add(models.AuditLog(
        tenant_id=tenant_id, actor_id=actor.id if actor else None,
        actor_role=actor.role if actor else "anonymous", action=action, resource_type=resource_type,
        resource_id=resource_id, subject_user_id=subject_user_id, detail=detail, ip=ip,
    ))


def _row(obj) -> dict:
    out = {}
    for col in obj.__table__.columns:
        v = getattr(obj, col.name)
        out[col.name] = v.isoformat() if hasattr(v, "isoformat") else v
    out.pop("token_hash", None)
    out.pop("password_hash", None)
    return out


def export_user_data(db: Session, user: models.User) -> dict:
    data = {"user": _row(user)}
    profile = db.get(models.Profile, user.id)
    data["profile"] = _row(profile) if profile else None
    for model in USER_TABLES:
        data[model.__tablename__] = [_row(r) for r in db.scalars(select(model).where(model.user_id == user.id))]
    data["care_team_links"] = [_row(r) for r in db.scalars(select(models.CareTeamLink).where(models.CareTeamLink.patient_id == user.id))]
    return data


def delete_user_data(db: Session, user: models.User) -> dict:
    """Hard-delete all personal data. Audit rows keep only the pseudonymous id (no content)."""
    counts = {}
    for model in USER_TABLES:
        counts[model.__tablename__] = db.execute(delete(model).where(model.user_id == user.id)).rowcount
    counts["care_team_links"] = db.execute(delete(models.CareTeamLink).where(
        (models.CareTeamLink.patient_id == user.id) | (models.CareTeamLink.member_id == user.id))).rowcount
    counts["auth_sessions"] = db.execute(delete(models.AuthSession).where(models.AuthSession.user_id == user.id)).rowcount
    counts["profiles"] = db.execute(delete(models.Profile).where(models.Profile.user_id == user.id)).rowcount
    db.execute(delete(models.User).where(models.User.id == user.id))
    # Derived artefacts: the BM25/Qdrant index only holds curated education content, never user data,
    # so no embeddings need purging. Backups expire under the configured backup retention window.
    return counts


def purge_expired(db: Session, today: date | None = None) -> int:
    today = today or date.today()
    removed = 0
    for profile in db.scalars(select(models.Profile)):
        cutoff = today - timedelta(days=profile.retention_days)
        removed += db.execute(delete(models.LogEntry).where(
            models.LogEntry.user_id == profile.user_id, models.LogEntry.logged_for < cutoff)).rowcount
    return removed
