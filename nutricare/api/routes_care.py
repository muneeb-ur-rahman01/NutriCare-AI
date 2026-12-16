"""Education Q&A, clinician / dietitian controls and caregiver access (FR-09, FR-10, PRD §3)."""
from __future__ import annotations

from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db
from ..schemas import ConstraintIn, ConstraintModifyIn, ConstraintReviewIn, PlanGenerateIn, QuestionIn, ResolveIn
from ..services import privacy, rag, safety
from ..services.constraints import SUPPORTED_PATHWAYS
from ..services.progress import compute_progress
from .deps import consent, get_link, has_consent, planning_context, require_permission
from .routes_me import constraint_out
from .routes_plans import create_plan, plan_out

router = APIRouter()


# ================================================================ education (RAG)
@router.get("/education/topics", tags=["education"])
def topics(_: models.User = Depends(require_permission("education:read"))):
    return rag.list_topics()


@router.post("/education/ask", tags=["education"])
def ask(body: QuestionIn, user: models.User = Depends(consent()), db: Session = Depends(get_db)):
    hits = safety.screen_text(body.question)
    if hits:
        safety.record_hits(db, user, hits, "education_question")
        db.commit()
        if safety.blocks_ai(hits):
            return {"answer": None, "citations": [], "safety": safety.safety_payload(hits)}
    result = rag.answer(body.question)
    result["safety"] = safety.safety_payload(hits)
    result["disclaimer"] = "General education from approved sources, not personal medical advice."
    return result


# ================================================================ clinician / dietitian
clin = APIRouter(prefix="/clinician", tags=["clinician"])
Clinician = require_permission("patients:clinical")
SafetyReviewer = require_permission("safety:review")


@clin.get("/patients")
def patients(user: models.User = Depends(Clinician), db: Session = Depends(get_db)):
    out = []
    for link in db.scalars(select(models.CareTeamLink).where(models.CareTeamLink.member_id == user.id, models.CareTeamLink.active.is_(True))):
        if not has_consent(db, link.patient_id, "clinician_sharing"):
            continue
        p = db.get(models.User, link.patient_id)
        open_events = db.scalars(select(models.SafetyEvent).where(models.SafetyEvent.user_id == p.id, models.SafetyEvent.status == "open")).all()
        pending = db.scalars(select(models.CareConstraint).where(models.CareConstraint.user_id == p.id, models.CareConstraint.status == "pending_review")).all()
        out.append({"patient_id": p.id, "display_name": p.display_name, "open_safety_events": len(open_events),
                    "constraints_awaiting_review": len(pending)})
    return out


@clin.get("/patients/{patient_id}/summary")
def patient_summary(patient_id: str, days: int = 14, user: models.User = Depends(Clinician), db: Session = Depends(get_db)):
    get_link(db, patient_id, user, "view_profile")
    patient = db.get(models.User, patient_id)
    profile = db.get(models.Profile, patient_id)
    out: dict = {"patient_id": patient_id, "display_name": patient.display_name}
    if profile:
        out["profile"] = {k: getattr(profile, k) for k in ("age_band", "diet_pattern", "religious_preferences", "goals",
                                                            "daily_kcal_goal", "meal_slots", "ed_risk_flag")}
    if has_consent(db, patient_id, "health_context"):
        out["allergies"] = [{"allergen": a.allergen, "kind": a.kind, "severity": a.severity}
                            for a in db.scalars(select(models.Allergy).where(models.Allergy.user_id == patient_id))]
        out["conditions"] = [{"code": c.code, "source": c.source, "notes": c.notes}
                             for c in db.scalars(select(models.HealthCondition).where(models.HealthCondition.user_id == patient_id))]
        out["constraints"] = [constraint_out(c) for c in db.scalars(select(models.CareConstraint).where(models.CareConstraint.user_id == patient_id))]
    if profile and has_consent(db, patient_id, "food_logs"):
        policy, _, snap, _ = planning_context(db, patient_id)
        out["progress"] = compute_progress(db, patient, snap, policy, days)
    out["safety_events"] = [_event_out(e) for e in db.scalars(select(models.SafetyEvent).where(models.SafetyEvent.user_id == patient_id)
                                                              .order_by(models.SafetyEvent.created_at.desc()))]
    out["supported_pathways"] = sorted(SUPPORTED_PATHWAYS)
    privacy.audit(db, user, "patient_summary_viewed", "user", patient_id, patient_id)
    db.commit()
    return out


@clin.post("/patients/{patient_id}/constraints", status_code=201)
def clinician_add_constraint(patient_id: str, body: ConstraintIn, user: models.User = Depends(Clinician), db: Session = Depends(get_db)):
    get_link(db, patient_id, user, "manage_constraints")
    if not has_consent(db, patient_id, "health_context"):
        raise HTTPException(403, "Patient has not consented to health-context processing")
    if body.pathway and body.pathway not in SUPPORTED_PATHWAYS:
        raise HTTPException(422, f"Pathway not supported in this release; supported: {sorted(SUPPORTED_PATHWAYS)}")
    now = datetime.now(timezone.utc)
    c = models.CareConstraint(user_id=patient_id, kind=body.kind, params=body.params, pathway=body.pathway, source="clinician",
                              status="approved", rationale=body.rationale, created_by=user.id, reviewed_by=user.id, reviewed_at=now,
                              effective_from=body.effective_from or date.today(), effective_to=body.effective_to)
    db.add(c)
    db.flush()
    privacy.audit(db, user, "constraint_created", "care_constraint", c.id, patient_id, kind=c.kind, params=c.params)
    db.commit()
    return constraint_out(c)


@clin.get("/review-queue")
def review_queue(user: models.User = Depends(Clinician), db: Session = Depends(get_db)):
    """Constraints reported or imported by linked patients that await clinician review."""
    out = []
    for link in db.scalars(select(models.CareTeamLink).where(models.CareTeamLink.member_id == user.id, models.CareTeamLink.active.is_(True))):
        if not (has_consent(db, link.patient_id, "clinician_sharing") and has_consent(db, link.patient_id, "health_context")):
            continue
        patient = db.get(models.User, link.patient_id)
        for c in db.scalars(select(models.CareConstraint).where(models.CareConstraint.user_id == link.patient_id,
                                                                models.CareConstraint.status == "pending_review")):
            out.append({**constraint_out(c), "patient_id": patient.id, "patient_name": patient.display_name,
                        "created_at": c.created_at.isoformat()})
    return sorted(out, key=lambda c: c["created_at"])


def _clinician_constraint(db: Session, cid: str, user: models.User) -> models.CareConstraint:
    c = db.get(models.CareConstraint, cid)
    if c is None:
        raise HTTPException(404, "Constraint not found")
    get_link(db, c.user_id, user, "manage_constraints")
    return c


@clin.post("/constraints/{cid}/review")
def review_constraint(cid: str, body: ConstraintReviewIn, user: models.User = Depends(Clinician), db: Session = Depends(get_db)):
    c = _clinician_constraint(db, cid, user)
    c.status = {"approve": "approved", "reject": "rejected", "retire": "retired"}[body.decision]
    c.reviewed_by, c.reviewed_at = user.id, datetime.now(timezone.utc)
    if body.note:
        c.rationale = f"{c.rationale or ''}\n[review] {body.note}".strip()
    privacy.audit(db, user, f"constraint_{c.status}", "care_constraint", c.id, c.user_id)
    db.commit()
    return constraint_out(c)


@clin.post("/constraints/{cid}/modify", status_code=201)
def modify_constraint(cid: str, body: ConstraintModifyIn, user: models.User = Depends(Clinician), db: Session = Depends(get_db)):
    """Versioned edit: the old row is retired and a new approved version supersedes it."""
    old = _clinician_constraint(db, cid, user)
    validated = ConstraintIn(kind=old.kind, params=body.params, pathway=old.pathway)
    old.status = "retired"
    now = datetime.now(timezone.utc)
    new = models.CareConstraint(user_id=old.user_id, kind=old.kind, params=validated.params, pathway=old.pathway, source="clinician",
                                status="approved", rationale=body.rationale or old.rationale, created_by=user.id, reviewed_by=user.id,
                                reviewed_at=now, effective_from=date.today(), effective_to=old.effective_to,
                                version=old.version + 1, supersedes=old.id)
    db.add(new)
    db.flush()
    privacy.audit(db, user, "constraint_modified", "care_constraint", new.id, old.user_id, previous=old.id, params=new.params)
    db.commit()
    return constraint_out(new)


@clin.post("/patients/{patient_id}/clear-ed-flag")
def clear_ed_flag(patient_id: str, body: ResolveIn, user: models.User = Depends(Clinician), db: Session = Depends(get_db)):
    get_link(db, patient_id, user, "manage_constraints")
    p = db.get(models.Profile, patient_id)
    if p is None:
        raise HTTPException(404, "No profile")
    p.ed_risk_flag = False
    privacy.audit(db, user, "ed_flag_cleared", "profile", patient_id, patient_id, note=body.note)
    db.commit()
    return {"ed_risk_flag": False}


def _event_out(e: models.SafetyEvent) -> dict:
    return {"id": e.id, "user_id": e.user_id, "rule_id": e.rule_id, "rule_version": e.rule_version, "category": e.category,
            "severity": e.severity, "trigger_source": e.trigger_source, "trigger_excerpt": e.trigger_excerpt,
            "escalation_path": e.escalation_path, "status": e.status, "resolution_note": e.resolution_note,
            "created_at": e.created_at.isoformat()}


@clin.get("/safety-events")
def clinician_events(status: str = "open", user: models.User = Depends(SafetyReviewer), db: Session = Depends(get_db)):
    ids = [l.patient_id for l in db.scalars(select(models.CareTeamLink).where(models.CareTeamLink.member_id == user.id, models.CareTeamLink.active.is_(True)))
           if has_consent(db, l.patient_id, "clinician_sharing")]
    q = select(models.SafetyEvent).where(models.SafetyEvent.user_id.in_(ids))
    if status != "all":
        q = q.where(models.SafetyEvent.status == status)
    names = {i: db.get(models.User, i).display_name for i in ids}
    return [{**_event_out(e), "patient_name": names.get(e.user_id)} for e in db.scalars(q.order_by(models.SafetyEvent.created_at.desc()))]


@clin.post("/safety-events/{eid}/resolve")
def resolve_event(eid: str, body: ResolveIn, user: models.User = Depends(SafetyReviewer), db: Session = Depends(get_db)):
    e = db.get(models.SafetyEvent, eid)
    if e is None:
        raise HTTPException(404, "Not found")
    get_link(db, e.user_id, user, "view_safety")
    e.status, e.resolved_by, e.resolution_note, e.resolved_at = "resolved", user.id, body.note, datetime.now(timezone.utc)
    privacy.audit(db, user, "safety_event_resolved", "safety_event", e.id, e.user_id)
    db.commit()
    return _event_out(e)


@clin.get("/exports")
def shared_exports(user: models.User = Depends(Clinician), db: Session = Depends(get_db)):
    out = []
    for ex in db.scalars(select(models.ProgressExport).order_by(models.ProgressExport.created_at.desc())):
        if user.id in (ex.shared_with or []) and has_consent(db, ex.user_id, "clinician_sharing"):
            out.append({"id": ex.id, "patient_id": ex.user_id, "created_at": ex.created_at.isoformat(), "markdown": ex.summary["markdown"]})
    return out


# ================================================================ caregiver (meal planning only)
care = APIRouter(prefix="/caregiver", tags=["caregiver"])
Caregiver = require_permission("patients:meal_planning")


@care.get("/patients")
def cg_patients(user: models.User = Depends(Caregiver), db: Session = Depends(get_db)):
    return [{"patient_id": l.patient_id, "display_name": db.get(models.User, l.patient_id).display_name, "scopes": l.scopes}
            for l in db.scalars(select(models.CareTeamLink).where(models.CareTeamLink.member_id == user.id, models.CareTeamLink.active.is_(True)))
            if has_consent(db, l.patient_id, "caregiver_sharing")]


@care.post("/patients/{patient_id}/plans/generate", status_code=201)
def cg_generate(patient_id: str, body: PlanGenerateIn, user: models.User = Depends(Caregiver), db: Session = Depends(get_db)):
    get_link(db, patient_id, user, "meal_planning")
    return _caregiver_view(plan_out(create_plan(db, user, patient_id, body.start_date or date.today(), body.days)))


@care.get("/patients/{patient_id}/plans/current")
def cg_current(patient_id: str, user: models.User = Depends(Caregiver), db: Session = Depends(get_db)):
    get_link(db, patient_id, user, "meal_planning")
    p = db.scalar(select(models.MealPlan).where(models.MealPlan.user_id == patient_id, models.MealPlan.status == "active")
                  .order_by(models.MealPlan.created_at.desc()))
    if p is None:
        raise HTTPException(404, "No active plan")
    out = _caregiver_view(plan_out(p))
    out["shopping_list"] = p.shopping_list
    return out


def _caregiver_view(plan: dict) -> dict:
    """Caregivers see meals and the shopping list, not health constraints or their provenance."""
    plan = dict(plan)
    inner = dict(plan["plan"])
    inner.pop("hard_constraints", None)
    inner.pop("conservative_flags", None)
    inner["notices"] = [n for n in inner.get("notices", []) if n["code"] in ("unverifiable_allergen",)]
    plan["plan"] = inner
    plan.pop("validation", None)
    return plan
