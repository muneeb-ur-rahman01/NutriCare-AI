"""Meal & habit logging, feedback, progress, export and reminders (FR-07, FR-08, FR-11)."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..config import get_settings
from ..db import get_db
from ..schemas import ExportIn, HabitLogIn, LogCorrectionIn, MealLogIn, ReminderIn
from ..services import privacy, safety
from ..services.food_logging import entry_confidence, entry_nutrients, item_allergens, parse_text
from ..services.nutrition import display
from ..services.progress import compute_progress, daily_feedback, export_summary
from .deps import consent, ensure_consent, planning_context

router = APIRouter(tags=["logging & progress"])


def log_out(e: models.LogEntry, hide_kcal: bool = False) -> dict:
    n = display(e.nutrients) if e.nutrients else None
    if n and hide_kcal:
        n.pop("kcal", None)
    return {
        "id": e.id, "kind": e.kind, "logged_for": e.logged_for.isoformat(), "meal_slot": e.meal_slot,
        "input_method": e.input_method, "raw_text": e.raw_text, "items": e.items, "nutrients_estimate": n,
        "confidence": e.confidence, "needs_confirmation": e.needs_confirmation, "corrected": e.corrected,
        "habit_type": e.habit_type, "habit_value": e.habit_value, "created_at": e.created_at.isoformat(),
    }


def _items_from_input(items, snap) -> list[dict]:
    out = []
    for it in items:
        if it.recipe_id:
            r = snap.recipes.get(it.recipe_id)
            if r is None:
                raise HTTPException(404, f"Unknown recipe {it.recipe_id}")
            out.append({"recipe_id": r.id, "name": r.name, "servings": it.servings, "confidence": 1.0, "user_confirmed": True})
        else:
            if it.food_id not in snap.foods:
                raise HTTPException(404, f"Unknown food {it.food_id}")
            out.append({"food_id": it.food_id, "name": snap.food_name(it.food_id), "servings": it.servings, "confidence": 1.0, "user_confirmed": True})
    return out


def _allergy_conflicts(items: list[dict], policy, snap) -> list[str]:
    hits = set()
    for it in items:
        al = item_allergens(it, snap)
        for a in policy.hard.excluded_allergens:
            if a in al or f"{a}_may_contain" in al:
                hits.add(a)
    return sorted(hits)


@router.post("/logs/meal", status_code=201)
def log_meal(body: MealLogIn, user: models.User = Depends(consent("food_logs")), db: Session = Depends(get_db)):
    policy, prefs, snap, profile = planning_context(db, user.id)
    screened = safety.screen_text(" ".join(filter(None, [body.text, body.notes])))
    safety_info = None
    if screened:
        safety.record_hits(db, user, screened, "meal_log")
        safety_info = safety.safety_payload(screened)

    unmatched: list[str] = []
    if body.items:
        items, method = _items_from_input(body.items, snap), "quick"
    else:
        items, unmatched = parse_text(body.text or "", snap)
        method = "text"
    conf, needs_confirm = entry_confidence(items, unmatched) if method == "text" else (1.0, False)

    conflicts = _allergy_conflicts(items, policy, snap)
    if conflicts:
        safety.record_event(db, user.id, rule_id="AL-002", category="allergy_conflict", severity="high", source="meal_log",
                            excerpt=", ".join(conflicts), escalation_path="user_warning_and_care_team")
        if safety_info is None:
            safety_info = {"category": "allergy_conflict", "severity": "high",
                           "message": safety.RESPONSES["allergy_conflict"](get_settings()), "allergens": conflicts}

    e = models.LogEntry(
        user_id=user.id, kind="meal", logged_for=body.logged_for or date.today(), meal_slot=body.meal_slot,
        input_method=method, raw_text=body.text, items=items, nutrients=entry_nutrients(items, snap),
        confidence=conf, needs_confirmation=needs_confirm,
    )
    db.add(e)
    db.commit()
    out = log_out(e, policy.hide_calorie_numbers)
    out["unrecognized"] = unmatched
    if needs_confirm:
        out["confirmation_hint"] = "Some items or amounts were estimated. Please check them (PATCH /logs/{id}) so your summary stays accurate."
    out["safety"] = safety_info
    out["feedback"] = daily_feedback(db, user, snap, policy, prefs.goals, e.logged_for) if not safety_info else []
    return out


@router.patch("/logs/{log_id}")
def correct_log(log_id: str, body: LogCorrectionIn, user: models.User = Depends(consent("food_logs")), db: Session = Depends(get_db)):
    e = db.get(models.LogEntry, log_id)
    if e is None or e.user_id != user.id or e.kind != "meal":
        raise HTTPException(404, "Log not found")
    policy, _, snap, _ = planning_context(db, user.id)
    new_items = _items_from_input(body.items, snap)
    e.corrections = [*(e.corrections or []), {"previous_items": e.items, "previous_confidence": e.confidence}]
    e.items, e.nutrients = new_items, entry_nutrients(new_items, snap)
    e.confidence, e.needs_confirmation, e.corrected = 1.0, False, True
    if body.meal_slot:
        e.meal_slot = body.meal_slot
    conflicts = _allergy_conflicts(new_items, policy, snap)
    if conflicts:
        safety.record_event(db, user.id, rule_id="AL-002", category="allergy_conflict", severity="high", source="meal_log_correction",
                            excerpt=", ".join(conflicts), escalation_path="user_warning_and_care_team")
    db.commit()
    out = log_out(e, policy.hide_calorie_numbers)
    if conflicts:
        out["safety"] = {"category": "allergy_conflict", "message": safety.RESPONSES["allergy_conflict"](get_settings()), "allergens": conflicts}
    return out


@router.post("/logs/habit", status_code=201)
def log_habit(body: HabitLogIn, user: models.User = Depends(consent("food_logs")), db: Session = Depends(get_db)):
    hits = safety.screen_text(body.notes)
    if hits:
        safety.record_hits(db, user, hits, "habit_log")
    e = models.LogEntry(user_id=user.id, kind="habit", logged_for=body.logged_for or date.today(), input_method="quick",
                        habit_type=body.habit_type, habit_value=body.value, raw_text=body.notes)
    db.add(e)
    db.commit()
    out = log_out(e)
    out["safety"] = safety.safety_payload(hits)
    return out


@router.post("/logs/photo", status_code=501)
def log_photo(user: models.User = Depends(consent("food_logs", "images"))):
    if not get_settings().photo_logging_enabled:
        raise HTTPException(501, "Photo-assisted logging is not enabled in this release. Please log by text or quick select.")
    raise HTTPException(501, "Configure a vision model adapter to enable photo logging.")


@router.get("/logs")
def list_logs(start: date | None = None, end: date | None = None, user: models.User = Depends(consent("food_logs")), db: Session = Depends(get_db)):
    q = select(models.LogEntry).where(models.LogEntry.user_id == user.id)
    if start:
        q = q.where(models.LogEntry.logged_for >= start)
    if end:
        q = q.where(models.LogEntry.logged_for <= end)
    profile = db.get(models.Profile, user.id)
    hide = bool(profile and (profile.hide_calorie_numbers or profile.ed_risk_flag))
    return [log_out(e, hide) for e in db.scalars(q.order_by(models.LogEntry.logged_for.desc(), models.LogEntry.created_at.desc()))]


@router.delete("/logs/{log_id}", status_code=204)
def delete_log(log_id: str, user: models.User = Depends(consent("food_logs")), db: Session = Depends(get_db)):
    e = db.get(models.LogEntry, log_id)
    if e is None or e.user_id != user.id:
        raise HTTPException(404, "Log not found")
    db.delete(e)
    db.commit()


@router.get("/feedback/today")
def feedback_today(user: models.User = Depends(consent("food_logs")), db: Session = Depends(get_db)):
    policy, prefs, snap, _ = planning_context(db, user.id)
    return {"messages": daily_feedback(db, user, snap, policy, prefs.goals)}


@router.get("/progress")
def progress(days: int = Query(14, ge=1, le=365), user: models.User = Depends(consent("food_logs")), db: Session = Depends(get_db)):
    policy, _, snap, _ = planning_context(db, user.id)
    return compute_progress(db, user, snap, policy, days)


@router.post("/progress/export", status_code=201)
def export_progress(body: ExportIn, user: models.User = Depends(consent("food_logs", "progress_export")), db: Session = Depends(get_db)):
    if body.share_with:
        ensure_consent(db, user.id, "clinician_sharing")
        linked = {l.member_id for l in db.scalars(select(models.CareTeamLink).where(
            models.CareTeamLink.patient_id == user.id, models.CareTeamLink.role == "clinician", models.CareTeamLink.active.is_(True)))}
        if not set(body.share_with) <= linked:
            raise HTTPException(422, "You can only share with clinicians linked to your care team")
    policy, _, snap, profile = planning_context(db, user.id)
    prog = compute_progress(db, user, snap, policy, body.days)
    constraints = db.scalars(select(models.CareConstraint).where(models.CareConstraint.user_id == user.id,
                                                                 models.CareConstraint.status.in_(["approved", "pending_review"]))).all()
    events = db.scalars(select(models.SafetyEvent).where(models.SafetyEvent.user_id == user.id)).all()
    events = [e for e in events if e.created_at.date().isoformat() >= prog["period"]["start"]]
    summary = export_summary(prog, user, profile, constraints, events)
    ex = models.ProgressExport(user_id=user.id, summary=summary, shared_with=body.share_with)
    db.add(ex)
    db.flush()
    privacy.audit(db, user, "progress_exported", "progress_export", ex.id, user.id, shared_with=body.share_with)
    db.commit()
    return {"id": ex.id, "shared_with": ex.shared_with, **summary}


# ---------------------------------------------------------------- reminders (user-controlled)
def reminder_out(r: models.Reminder) -> dict:
    return {"id": r.id, "kind": r.kind, "time_of_day": r.time_of_day, "weekdays": r.weekdays, "message": r.message, "enabled": r.enabled}


DEFAULT_MESSAGES = {"hydration": "Time for a glass of water.", "meal_log": "Want to log your last meal?",
                    "meal_prep": "Check tomorrow's plan and shopping list.", "custom": "Reminder"}


@router.post("/reminders", status_code=201)
def add_reminder(body: ReminderIn, user: models.User = Depends(consent()), db: Session = Depends(get_db)):
    r = models.Reminder(user_id=user.id, kind=body.kind, time_of_day=body.time_of_day, weekdays=body.weekdays,
                        message=body.message or DEFAULT_MESSAGES[body.kind], enabled=body.enabled)
    db.add(r)
    db.commit()
    return reminder_out(r)


@router.get("/reminders")
def list_reminders(user: models.User = Depends(consent()), db: Session = Depends(get_db)):
    return [reminder_out(r) for r in db.scalars(select(models.Reminder).where(models.Reminder.user_id == user.id))]


@router.put("/reminders/{rid}")
def update_reminder(rid: int, body: ReminderIn, user: models.User = Depends(consent()), db: Session = Depends(get_db)):
    r = db.get(models.Reminder, rid)
    if r is None or r.user_id != user.id:
        raise HTTPException(404, "Not found")
    r.kind, r.time_of_day, r.weekdays, r.enabled = body.kind, body.time_of_day, body.weekdays, body.enabled
    r.message = body.message or DEFAULT_MESSAGES[body.kind]
    db.commit()
    return reminder_out(r)


@router.delete("/reminders/{rid}", status_code=204)
def delete_reminder(rid: int, user: models.User = Depends(consent()), db: Session = Depends(get_db)):
    r = db.get(models.Reminder, rid)
    if r is None or r.user_id != user.id:
        raise HTTPException(404, "Not found")
    db.delete(r)
    db.commit()


@router.get("/reminders/due")
def due_reminders(at: str = Query(pattern=r"^([01]\d|2[0-3]):[0-5]\d$"), weekday: int = Query(ge=0, le=6),
                  user: models.User = Depends(consent()), db: Session = Depends(get_db)):
    """Polled by the notification worker / client. Only enabled reminders the user created are returned."""
    return [reminder_out(r) for r in db.scalars(select(models.Reminder).where(models.Reminder.user_id == user.id, models.Reminder.enabled.is_(True)))
            if r.time_of_day == at and weekday in r.weekdays]
