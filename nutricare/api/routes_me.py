"""Onboarding, consent, profile & health context, care team, privacy rights (PRD §4, FR-01/02, §9)."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..config import get_settings
from ..db import get_db
from ..schemas import (AllergyIn, CareLinkIn, CarePlanImportIn, ConditionIn, ConsentIn, ConstraintIn, ProfileIn,
                       SymptomIn)
from ..services import catalog, privacy, rbac, safety
from ..services.constraints import HIGH_RISK_CONDITIONS, RESTRICTIVE_KINDS, resolve_term
from .deps import CONSENT_SCOPES, consent, current_user, require_permission

router = APIRouter(tags=["onboarding & profile"])

PRODUCT_LIMITS = [
    "NutriCare AI offers general nutrition ideas and habit support. It does not diagnose, treat or cure any disease.",
    "It never tells you to start, stop or change medication.",
    "Therapeutic diets come only from your clinician or registered dietitian; the app follows the limits they set.",
    "Nutrient numbers are estimates, not measurements.",
    "In an emergency, contact your local emergency services, not this app.",
]


@router.get("/onboarding/notice")
def notice():
    s = get_settings()
    return {
        "version": s.notice_version,
        "product_limits": PRODUCT_LIMITS,
        "privacy": [
            "We collect only what is needed for the features you turn on, and keep profile, health details, logs and photos separately.",
            "Your health data, logs and photos are not used to train AI models.",
            "You can export, correct or delete your data at any time. Logs are deleted after your chosen retention period.",
        ],
        "consent_scopes": CONSENT_SCOPES,
        "required_to_start": ["terms_and_limits", "profile_processing"],
    }


@router.get("/me")
def me(user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    consents = {c.scope: c.granted for c in db.scalars(select(models.Consent).where(models.Consent.user_id == user.id))}
    return {"id": user.id, "role": user.role, "role_label": rbac.ROLE_LABELS.get(user.role, user.role), "display_name": user.display_name,
            "email": user.email, "tenant_id": user.tenant_id, "permissions": sorted(rbac.permissions_for(user.role)),
            "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
            "consents": consents, "has_profile": db.get(models.Profile, user.id) is not None}


@router.put("/me/consents/{scope}")
def set_consent(scope: str, body: ConsentIn, user: models.User = Depends(require_permission("self:manage")), db: Session = Depends(get_db)):
    if scope not in CONSENT_SCOPES:
        raise HTTPException(404, f"Unknown scope; choose from {sorted(CONSENT_SCOPES)}")
    c = db.scalar(select(models.Consent).where(models.Consent.user_id == user.id, models.Consent.scope == scope))
    if c is None:
        c = models.Consent(user_id=user.id, scope=scope, granted=body.granted, notice_version=get_settings().notice_version)
        db.add(c)
    else:
        c.granted, c.notice_version = body.granted, get_settings().notice_version
    privacy.audit(db, user, "consent_granted" if body.granted else "consent_withdrawn", "consent", scope, user.id)
    db.commit()
    return {"scope": scope, "granted": body.granted}


@router.put("/me/profile")
def put_profile(body: ProfileIn, user: models.User = Depends(consent("profile_processing")), db: Session = Depends(get_db)):
    s = get_settings()
    warnings = []
    if body.daily_kcal_goal is not None and not (s.min_daily_kcal_user_goal <= body.daily_kcal_goal <= s.max_daily_kcal_user_goal):
        # Do not accept extreme restriction targets from the user (PRD §7).
        raise HTTPException(422, {
            "error": "calorie_goal_out_of_range",
            "message": f"For safety, calorie goals set in the app must be between {s.min_daily_kcal_user_goal} and "
                       f"{s.max_daily_kcal_user_goal}. If you need a different target, your clinician or dietitian can set it with you.",
        })
    if body.age_band == "under_18" and ("weight_management" in body.goals or body.daily_kcal_goal):
        warnings.append("Weight and calorie goals aren't used for under-18s. A parent, caregiver or clinician can help set goals.")
    p = db.get(models.Profile, user.id)
    data = body.model_dump()
    if p is None:
        p = models.Profile(user_id=user.id, **data)
        db.add(p)
    else:
        for k, v in data.items():
            setattr(p, k, v)
    snap = catalog.get_snapshot(db)
    for term in body.excluded_ingredients + body.disliked_foods:
        if resolve_term(term, snap)[0] == "none":
            warnings.append(f"'{term}' doesn't match a food in our list.")
    privacy.audit(db, user, "profile_updated", "profile", user.id, user.id)
    db.commit()
    return {"profile": _profile_out(p), "warnings": warnings}


def _profile_out(p: models.Profile) -> dict:
    return {c.name: getattr(p, c.name) for c in p.__table__.columns if c.name not in ("user_id", "updated_at")}


@router.get("/me/profile")
def get_profile(user: models.User = Depends(consent("profile_processing")), db: Session = Depends(get_db)):
    p = db.get(models.Profile, user.id)
    if p is None:
        raise HTTPException(404, "No profile yet")
    return _profile_out(p)


# ---------------------------------------------------------------- health context
@router.post("/me/allergies", status_code=201)
def add_allergy(body: AllergyIn, user: models.User = Depends(consent("health_context")), db: Session = Depends(get_db)):
    a = models.Allergy(user_id=user.id, allergen=body.allergen.strip().lower(), kind=body.kind, severity=body.severity)
    db.add(a)
    db.flush()
    kind, values = resolve_term(a.allergen, catalog.get_snapshot(db))
    privacy.audit(db, user, "allergy_added", "allergy", str(a.id), user.id)
    db.commit()
    out = {"id": a.id, "allergen": a.allergen, "kind": a.kind, "severity": a.severity, "matched_as": kind, "matched": sorted(values)}
    if kind == "none":
        out["warning"] = "This doesn't match our food list, so it can't be checked automatically. Please check labels and confirm with your clinician."
    if a.severity in ("severe", "anaphylaxis"):
        out["advice"] = "For severe allergies, keep your emergency plan and medicines with you, and confirm your plan with your clinician."
    return out


@router.get("/me/allergies")
def list_allergies(user: models.User = Depends(consent("health_context")), db: Session = Depends(get_db)):
    return [{"id": a.id, "allergen": a.allergen, "kind": a.kind, "severity": a.severity}
            for a in db.scalars(select(models.Allergy).where(models.Allergy.user_id == user.id))]


@router.delete("/me/allergies/{allergy_id}", status_code=204)
def delete_allergy(allergy_id: int, user: models.User = Depends(consent("health_context")), db: Session = Depends(get_db)):
    a = db.get(models.Allergy, allergy_id)
    if a is None or a.user_id != user.id:
        raise HTTPException(404, "Not found")
    db.delete(a)
    privacy.audit(db, user, "allergy_removed", "allergy", str(allergy_id), user.id)
    db.commit()


@router.post("/me/conditions", status_code=201)
def add_condition(body: ConditionIn, user: models.User = Depends(consent("health_context")), db: Session = Depends(get_db)):
    c = models.HealthCondition(user_id=user.id, code=body.code, notes=body.notes)
    db.add(c)
    db.flush()
    privacy.audit(db, user, "condition_added", "condition", str(c.id), user.id)
    db.commit()
    out = {"id": c.id, "code": c.code}
    if c.code in HIGH_RISK_CONDITIONS:
        out["notice"] = "Thanks for telling us. For this condition we'll keep suggestions general until your clinician or dietitian adds your care-plan limits."
    return out


@router.get("/me/conditions")
def list_conditions(user: models.User = Depends(consent("health_context")), db: Session = Depends(get_db)):
    return [{"id": c.id, "code": c.code, "source": c.source, "notes": c.notes}
            for c in db.scalars(select(models.HealthCondition).where(models.HealthCondition.user_id == user.id))]


def constraint_out(c: models.CareConstraint) -> dict:
    return {
        "id": c.id, "kind": c.kind, "params": c.params, "pathway": c.pathway, "source": c.source, "status": c.status,
        "rationale": c.rationale, "created_by": c.created_by, "reviewed_by": c.reviewed_by,
        "reviewed_at": c.reviewed_at.isoformat() if c.reviewed_at else None,
        "effective_from": c.effective_from.isoformat() if c.effective_from else None,
        "effective_to": c.effective_to.isoformat() if c.effective_to else None,
        "version": c.version, "supersedes": c.supersedes,
        "enforced_now": c.status in ("approved", "pending_review") and c.kind in RESTRICTIVE_KINDS or c.status == "approved",
    }


@router.post("/me/constraints", status_code=201)
def add_user_constraint(body: ConstraintIn, user: models.User = Depends(consent("health_context")), db: Session = Depends(get_db)):
    """A restriction the user says their clinician gave them. Restrictions apply now; targets wait for review."""
    c = models.CareConstraint(user_id=user.id, kind=body.kind, params=body.params, pathway=body.pathway,
                              source="user_reported", status="pending_review", rationale=body.rationale,
                              created_by=user.id, effective_from=body.effective_from, effective_to=body.effective_to)
    db.add(c)
    db.flush()
    privacy.audit(db, user, "constraint_reported", "care_constraint", c.id, user.id, kind=c.kind)
    db.commit()
    return constraint_out(c)


@router.get("/me/constraints")
def list_constraints(user: models.User = Depends(consent("health_context")), db: Session = Depends(get_db)):
    return [constraint_out(c) for c in db.scalars(select(models.CareConstraint).where(models.CareConstraint.user_id == user.id))]


@router.post("/me/care-plan/import")
def import_care_plan(body: CarePlanImportIn, user: models.User = Depends(consent("health_context")), db: Session = Depends(get_db)):
    """Two-step import: preview first, then save only with explicit confirmation (PRD §4)."""
    preview = [{"kind": c.kind, "params": c.params, "applies": "now" if c.kind in RESTRICTIVE_KINDS else "after clinician approval"}
               for c in body.constraints]
    if not body.confirm:
        return {"confirmed": False, "preview": preview,
                "message": f"Please check these {len(preview)} items from {body.clinician_name}'s plan dated {body.document_date}. Resubmit with confirm=true to save."}
    saved = []
    for ci in body.constraints:
        c = models.CareConstraint(user_id=user.id, kind=ci.kind, params=ci.params, pathway=ci.pathway, source="care_plan_import",
                                  status="pending_review", created_by=user.id,
                                  rationale=f"Imported from plan by {body.clinician_name} dated {body.document_date}. {ci.rationale or ''}".strip(),
                                  effective_from=ci.effective_from, effective_to=ci.effective_to)
        db.add(c)
        db.flush()
        saved.append(constraint_out(c))
    privacy.audit(db, user, "care_plan_imported", "care_constraint", None, user.id, count=len(saved))
    db.commit()
    return {"confirmed": True, "saved": saved}


# ---------------------------------------------------------------- care team
@router.post("/me/care-team", status_code=201)
def link_member(body: CareLinkIn, user: models.User = Depends(require_permission("self:manage")), db: Session = Depends(get_db)):
    from .deps import ensure_consent
    ensure_consent(db, user.id, "terms_and_limits", "clinician_sharing" if body.role == "clinician" else "caregiver_sharing")
    member = db.get(models.User, body.member_id)
    if member is None or member.tenant_id != user.tenant_id or member.role != body.role:
        raise HTTPException(404, f"No {body.role} with that id in your organisation")
    scopes = ["view_profile", "view_logs", "view_progress", "manage_constraints", "view_safety"] if body.role == "clinician" else ["meal_planning"]
    link = db.scalar(select(models.CareTeamLink).where(models.CareTeamLink.patient_id == user.id, models.CareTeamLink.member_id == member.id))
    if link is None:
        link = models.CareTeamLink(patient_id=user.id, member_id=member.id, role=body.role, scopes=scopes)
        db.add(link)
    else:
        link.active, link.scopes = True, scopes
    privacy.audit(db, user, "care_team_linked", "care_team_link", member.id, user.id, role=body.role)
    db.commit()
    return {"member_id": member.id, "display_name": member.display_name, "role": body.role, "scopes": scopes}


@router.get("/me/care-team")
def list_team(user: models.User = Depends(require_permission("self:manage")), db: Session = Depends(get_db)):
    out = []
    for link in db.scalars(select(models.CareTeamLink).where(models.CareTeamLink.patient_id == user.id, models.CareTeamLink.active.is_(True))):
        m = db.get(models.User, link.member_id)
        out.append({"member_id": link.member_id, "display_name": m.display_name if m else None, "role": link.role, "scopes": link.scopes})
    return out


@router.delete("/me/care-team/{member_id}", status_code=204)
def unlink(member_id: str, user: models.User = Depends(require_permission("self:manage")), db: Session = Depends(get_db)):
    link = db.scalar(select(models.CareTeamLink).where(models.CareTeamLink.patient_id == user.id, models.CareTeamLink.member_id == member_id))
    if link is None:
        raise HTTPException(404, "Not linked")
    link.active = False
    privacy.audit(db, user, "care_team_unlinked", "care_team_link", member_id, user.id)
    db.commit()


# ---------------------------------------------------------------- symptoms & safety
@router.post("/me/symptoms")
def report_symptoms(body: SymptomIn, user: models.User = Depends(consent()), db: Session = Depends(get_db)):
    hits = safety.screen_text(body.text)
    if hits:
        safety.record_hits(db, user, hits, "symptom_report")
        db.commit()
        return {"recorded": True, "safety": safety.safety_payload(hits)}
    ev = safety.record_event(db, user.id, rule_id="SYM-000", category="symptom_report", severity="low", source="symptom_report",
                             excerpt=body.text[:300], escalation_path="clinician_review_queue",
                             response="Thanks, your note has been saved. Your linked clinician can see it. If you feel unwell or symptoms get worse, contact your clinician.")
    db.commit()
    return {"recorded": True, "safety": None, "message": ev.response}


@router.get("/me/safety-events")
def my_events(user: models.User = Depends(require_permission("self:manage")), db: Session = Depends(get_db)):
    return [{"id": e.id, "category": e.category, "severity": e.severity, "response": e.response, "status": e.status,
             "created_at": e.created_at.isoformat()}
            for e in db.scalars(select(models.SafetyEvent).where(models.SafetyEvent.user_id == user.id).order_by(models.SafetyEvent.created_at.desc()))]


# ---------------------------------------------------------------- privacy rights
@router.get("/me/export")
def export_my_data(user: models.User = Depends(require_permission("self:manage")), db: Session = Depends(get_db)):
    privacy.audit(db, user, "data_exported", "user", user.id, user.id)
    db.commit()
    return {"exported_at": datetime.now(timezone.utc).isoformat(), "data": privacy.export_user_data(db, user)}


@router.delete("/me")
def delete_me(user: models.User = Depends(require_permission("self:manage")), db: Session = Depends(get_db)):
    counts = privacy.delete_user_data(db, user)
    privacy.audit(db, None, "user_deleted", "user", user.id, user.id, rows=sum(counts.values()))
    db.commit()
    return {"deleted": True, "rows_removed": counts}
