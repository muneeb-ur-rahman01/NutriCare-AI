"""Progress trends, non-judgmental feedback and clinician export (FR-08, FR-11).

Summaries describe trends and adherence *estimates*; they are never presented as clinical outcomes.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from .catalog import CatalogSnapshot
from .constraints import PlanningPolicy
from .food_logging import item_veg_servings
from .nutrition import add, display, empty

CALC_METHOD = (
    "Daily totals are the sum of catalog-based estimates for meals you logged (corrected values used where you "
    "edited them). Adherence = planned meal slots with a logged meal / planned meal slots. Days without logs "
    "are marked missing and excluded from averages."
)


def _active_plan_by_date(db: Session, user_id: str) -> dict[str, list[str]]:
    plans = db.scalars(select(models.MealPlan).where(models.MealPlan.user_id == user_id).order_by(models.MealPlan.created_at)).all()
    slots: dict[str, list[str]] = {}
    for p in plans:  # later plans overwrite earlier ones for the same date
        for d in p.plan["days"]:
            slots[d["date"]] = [m["slot"] for m in d["meals"]]
    return slots


def compute_progress(db: Session, user: models.User, snapshot: CatalogSnapshot, policy: PlanningPolicy,
                     days: int = 14, end: date | None = None) -> dict:
    end = end or date.today()
    start = end - timedelta(days=days - 1)
    logs = db.scalars(select(models.LogEntry).where(
        models.LogEntry.user_id == user.id, models.LogEntry.logged_for >= start, models.LogEntry.logged_for <= end)).all()
    planned = _active_plan_by_date(db, user.id)
    by_day: dict[date, list[models.LogEntry]] = defaultdict(list)
    for entry in logs:
        by_day[entry.logged_for].append(entry)

    rows = []
    for i in range(days):
        d = start + timedelta(days=i)
        entries = by_day.get(d, [])
        meals = [e for e in entries if e.kind == "meal"]
        habits = [e for e in entries if e.kind == "habit"]
        totals = empty()
        veg = 0.0
        low_conf = 0
        for m in meals:
            totals = add(totals, m.nutrients or {})
            veg += sum(item_veg_servings(it, snapshot) for it in m.items or [])
            low_conf += int(m.needs_confirmation)
        water = sum(h.habit_value or 0 for h in habits if h.habit_type == "water_glasses")
        plan_slots = planned.get(d.isoformat(), [])
        logged_slots = {m.meal_slot for m in meals if m.meal_slot}
        adherence = round(len(set(plan_slots) & logged_slots) / len(plan_slots), 2) if plan_slots else None
        shown = display(totals) if meals else None
        if shown and policy.hide_calorie_numbers:
            shown.pop("kcal", None)
        rows.append({
            "date": d.isoformat(),
            "missing_data": not entries,
            "meals_logged": len(meals),
            "unconfirmed_entries": low_conf,
            "nutrients_estimate": shown,
            "vegetable_servings_estimate": round(veg, 1) if meals else None,
            "water_glasses": water if habits else None,
            "planned_meals": len(plan_slots),
            "adherence_estimate": adherence,
        })

    with_data = [r for r in rows if r["meals_logged"]]
    avg = None
    if with_data:
        keys = with_data[0]["nutrients_estimate"].keys()
        avg = {k: round(sum(r["nutrients_estimate"][k] for r in with_data) / len(with_data)) for k in keys}
    adh = [r["adherence_estimate"] for r in rows if r["adherence_estimate"] is not None and not r["missing_data"]]
    return {
        "period": {"start": start.isoformat(), "end": end.isoformat(), "days": days},
        "days": rows,
        "summary": {
            "days_with_logs": len(with_data),
            "logging_coverage": round(len(with_data) / days, 2),
            "average_daily_nutrients_estimate": avg,
            "average_adherence_estimate": round(sum(adh) / len(adh), 2) if adh else None,
        },
        "calculation_method": CALC_METHOD,
        "disclaimer": "These are estimates from your own logs, not clinical measurements, and are not a substitute for clinical monitoring.",
    }


def daily_feedback(db: Session, user: models.User, snapshot: CatalogSnapshot, policy: PlanningPolicy,
                   goals: set[str], day: date | None = None) -> list[str]:
    """Gentle, non-judgmental habit feedback. Never moralises food ('good/bad', 'cheat')."""
    day = day or date.today()
    p = compute_progress(db, user, snapshot, policy, days=1, end=day)["days"][0]
    msgs: list[str] = []
    if p["missing_data"]:
        return ["Nothing logged yet today, and that's okay. Logging even one meal can help you notice patterns."]
    msgs.append(f"You've logged {p['meals_logged']} meal{'s' if p['meals_logged'] != 1 else ''} today. Thanks for checking in.")
    veg = p["vegetable_servings_estimate"] or 0
    if "more_vegetables" in goals:
        if veg >= 3:
            msgs.append("You're including plenty of vegetables today. Nice work toward your goal.")
        else:
            msgs.append("Adding a sabzi, salad or kachumber to your next meal is an easy way to include more vegetables.")
    if p["water_glasses"] is not None and p["water_glasses"] < 6:
        msgs.append("A glass of water with your next meal is a simple step toward your hydration habit.")
    if "sodium_mg" in policy.hard.per_day_max and p["nutrients_estimate"]:
        limit = policy.hard.per_day_max["sodium_mg"][0]
        if p["nutrients_estimate"]["sodium_mg"] >= 0.8 * limit:
            msgs.append("Today's logged meals are getting close to the sodium limit on your care plan. A lower-salt option for your next meal could help.")
    if p["unconfirmed_entries"]:
        msgs.append("Some entries were estimated from your description. Please check them so your summary stays accurate.")
    return msgs


def export_summary(progress: dict, user: models.User, profile: models.Profile | None,
                   constraints: list[models.CareConstraint], safety_events: list[models.SafetyEvent]) -> dict:
    s = progress["summary"]
    lines = [
        f"# NutriCare AI progress summary for {user.display_name}",
        f"Period: {progress['period']['start']} to {progress['period']['end']}",
        "",
        f"- Days with logged meals: {s['days_with_logs']} of {progress['period']['days']} (coverage {int(s['logging_coverage'] * 100)}%)",
        f"- Average plan adherence (estimate): {'n/a' if s['average_adherence_estimate'] is None else str(int(s['average_adherence_estimate'] * 100)) + '%'}",
    ]
    if s["average_daily_nutrients_estimate"]:
        lines.append("- Average daily intake estimate on logged days: " + ", ".join(f"{k} {v}" for k, v in s["average_daily_nutrients_estimate"].items()))
    if constraints:
        lines.append("")
        lines.append("## Care-plan constraints in effect")
        for c in constraints:
            lines.append(f"- {c.kind} {c.params} (source: {c.source}, status: {c.status}, v{c.version})")
    if safety_events:
        lines.append("")
        lines.append(f"## Safety events in period: {len(safety_events)}")
        for e in safety_events:
            lines.append(f"- {e.created_at.date().isoformat()} {e.category} ({e.severity}), status {e.status}")
    lines += ["", "_" + progress["disclaimer"] + " " + progress["calculation_method"] + "_"]
    return {"progress": progress, "markdown": "\n".join(lines)}
