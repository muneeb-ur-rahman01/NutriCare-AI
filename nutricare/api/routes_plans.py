"""Meal plans, swaps, shopping list and feedback (FR-04/05/06, PRD §4 & §7)."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..config import get_settings
from ..db import get_db
from ..schemas import FeedbackIn, PlanGenerateIn, SwapIn
from ..services import privacy, safety
from ..services.constraints import validate_plan
from ..services.llm import LLMClient, explain_plan
from ..services.recommender import PLANNER_VERSION, PlanInfeasible, generate_plan, regenerate_day_with_swap
from ..services.shopping import build_shopping_list
from .deps import consent, planning_context

router = APIRouter(prefix="/plans", tags=["meal plans"])


def plan_out(p: models.MealPlan) -> dict:
    return {
        "id": p.id, "start_date": p.start_date.isoformat(), "days": p.days, "status": p.status,
        "plan": p.plan, "rationale": p.rationale, "rationale_source": p.rationale_source,
        "validation": p.validation, "generated_by": p.generated_by, "catalog_version": p.catalog_version,
        "created_at": p.created_at.isoformat(),
    }


def _forbidden_terms(policy, snap) -> set[str]:
    terms = set(policy.hard.excluded_allergens)
    for fid in policy.hard.excluded_food_ids:
        terms.add(snap.food_name(fid))
    return terms


def create_plan(db: Session, actor: models.User, patient_id: str, start: date, days: int) -> models.MealPlan:
    """Shared by users and permitted caregivers. Validation must pass or nothing is stored."""
    policy, prefs, snap, _ = planning_context(db, patient_id, start)
    try:
        plan = generate_plan(snap, policy, prefs, start, days)
    except PlanInfeasible as exc:
        raise HTTPException(422, {"error": "no_safe_plan", "message": str(exc), "notices": policy.notices})
    validation = validate_plan(plan, policy.hard, snap)
    if not validation["passed"]:
        # Should never happen (planner already filters). Block, record, and alert.
        safety.record_event(db, patient_id, rule_id="CV-001", category="constraint_violation_blocked", severity="critical",
                            source="plan_validation", excerpt=str(validation["violations"][:3])[:300],
                            escalation_path="engineering_and_clinical_safety_review",
                            response="A plan failed final safety validation and was not shown.")
        db.commit()
        raise HTTPException(500, {"error": "plan_failed_validation", "message": "We couldn't produce a plan that passed our safety checks. The issue has been logged."})
    rationale, source = explain_plan(plan, forbidden_terms=_forbidden_terms(policy, snap), hide_weight_talk=policy.ignore_weight_goals)
    for old in db.scalars(select(models.MealPlan).where(models.MealPlan.user_id == patient_id, models.MealPlan.status == "active")):
        old.status = "superseded"
    mp = models.MealPlan(
        user_id=patient_id, start_date=start, days=days, targets=plan["targets"], plan=plan,
        shopping_list=build_shopping_list(plan, snap, get_settings().currency), validation=validation,
        rationale=rationale, rationale_source=source,
        generated_by=f"{PLANNER_VERSION}+{validation['engine_version']}+llm:{LLMClient().model_id}",
        catalog_version=snap.version, created_by=actor.id,
    )
    db.add(mp)
    db.flush()
    privacy.audit(db, actor, "plan_generated", "meal_plan", mp.id, patient_id, days=days)
    db.commit()
    return mp


def _get_plan(db: Session, plan_id: str, user_id: str) -> models.MealPlan:
    p = db.get(models.MealPlan, plan_id)
    if p is None or p.user_id != user_id:
        raise HTTPException(404, "Plan not found")
    return p


@router.post("/generate", status_code=201)
def generate(body: PlanGenerateIn, user: models.User = Depends(consent("profile_processing")), db: Session = Depends(get_db)):
    start = body.start_date or date.today()
    return plan_out(create_plan(db, user, user.id, start, body.days))


@router.get("/current")
def current(user: models.User = Depends(consent("profile_processing")), db: Session = Depends(get_db)):
    p = db.scalar(select(models.MealPlan).where(models.MealPlan.user_id == user.id, models.MealPlan.status == "active")
                  .order_by(models.MealPlan.created_at.desc()))
    if p is None:
        raise HTTPException(404, "No active plan; POST /plans/generate")
    return plan_out(p)


@router.get("/{plan_id}")
def get_plan(plan_id: str, user: models.User = Depends(consent("profile_processing")), db: Session = Depends(get_db)):
    return plan_out(_get_plan(db, plan_id, user.id))


@router.get("/{plan_id}/shopping-list")
def shopping_list(plan_id: str, user: models.User = Depends(consent("profile_processing")), db: Session = Depends(get_db)):
    return _get_plan(db, plan_id, user.id).shopping_list


@router.post("/{plan_id}/swap")
def swap(plan_id: str, body: SwapIn, user: models.User = Depends(consent("profile_processing")), db: Session = Depends(get_db)):
    """User rejects a meal and picks another; the day is re-validated against every hard constraint."""
    p = _get_plan(db, plan_id, user.id)
    idx = (body.date - p.start_date).days
    if not 0 <= idx < p.days:
        raise HTTPException(422, "Date is outside this plan")
    policy, prefs, snap, _ = planning_context(db, user.id, body.date)
    recipe = snap.recipes.get(body.recipe_id)
    if recipe is None:
        raise HTTPException(404, "Recipe not found in approved catalog")
    if not any(m["slot"] == body.slot for m in p.plan["days"][idx]["meals"]):
        raise HTTPException(422, f"No {body.slot} in that day's plan")
    import copy
    plan = copy.deepcopy(p.plan)
    try:
        plan = regenerate_day_with_swap(plan, idx, body.slot, recipe, snap, policy, prefs)
    except PlanInfeasible as exc:
        raise HTTPException(422, {"error": "swap_not_allowed", "message": str(exc)})
    validation = validate_plan(plan, policy.hard, snap)
    if not validation["passed"]:
        raise HTTPException(422, {"error": "swap_not_allowed", "violations": validation["violations"]})
    p.plan, p.validation = plan, validation
    p.shopping_list = build_shopping_list(plan, snap, get_settings().currency)
    privacy.audit(db, user, "plan_meal_swapped", "meal_plan", p.id, user.id, slot=body.slot, recipe=body.recipe_id)
    db.commit()
    return plan_out(p)


@router.post("/feedback", status_code=201)
def feedback(body: FeedbackIn, user: models.User = Depends(consent("profile_processing")), db: Session = Depends(get_db)):
    db.add(models.MealFeedback(user_id=user.id, recipe_id=body.recipe_id, rating=body.rating, reason=body.reason))
    db.commit()
    return {"saved": True, "message": "Thanks. We'll use this to tune future suggestions."}


@router.get("/recipes/options")
def recipe_options(slot: str, user: models.User = Depends(consent("profile_processing")), db: Session = Depends(get_db)):
    """Recipes the user may swap in for a slot: already filtered by every hard constraint."""
    from ..services.recommender import feasible_candidates
    if slot not in ("breakfast", "lunch", "dinner", "snack"):
        raise HTTPException(422, "slot must be breakfast, lunch, dinner or snack")
    policy, prefs, snap, _ = planning_context(db, user.id, date.today())
    by_slot, _ = feasible_candidates(snap, policy, type(prefs)(**{**prefs.__dict__, "slots": [slot]}))
    return [{"recipe_id": r.id, "name": r.name, "prep_minutes": r.prep_minutes} for r in sorted(by_slot.get(slot, []), key=lambda r: r.name)]
