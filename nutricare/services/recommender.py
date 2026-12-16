"""Hybrid rules + ranking meal planner (PRD §6 'Recommendation engine', FR-04/05/06).

Pipeline per request:
  1. Hard filter: every candidate recipe must pass check_recipe() for the user's policy.
  2. Rank: preference, feedback, goals, cost, prep time, variety (soft scores only).
  3. Per day: enumerate top-K x slots combinations, pick the best one whose *day totals and
     scaled portions* still satisfy all hard limits (a small exhaustive constraint solve).
  4. Attach recipe substitutions and ingredient swaps that are themselves constraint-safe.
The caller re-validates the result with constraints.validate_plan() before storing it.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from datetime import date, timedelta

from .catalog import CatalogSnapshot, DerivedRecipe
from .constraints import PlanningPolicy, check_day, check_recipe, day_totals, validate_food_for_user
from .nutrition import display, scale

PLANNER_VERSION = "planner-1.0.0"
SLOT_SHARE = {"breakfast": 0.25, "lunch": 0.32, "dinner": 0.32, "snack": 0.11}
PORTION_FACTORS = (0.75, 1.0, 1.25, 1.5)
TOP_K = 6

UNCERTAINTY_NOTE = (
    "Nutrient values are estimates calculated from catalog data (approximate USDA FoodData Central values) "
    "and rounded. Real values vary with recipes, brands, cooking and portion size. Spices, herbs and lemon "
    "are not counted. Use these numbers as a guide, not a measurement."
)


class PlanInfeasible(Exception):
    pass


@dataclass
class Preferences:
    slots: list[str]
    liked_cuisines: set[str] = field(default_factory=set)
    disliked_food_ids: set[str] = field(default_factory=set)
    goals: set[str] = field(default_factory=set)
    budget_per_day: float | None = None
    max_prep_minutes: int | None = None
    equipment: set[str] = field(default_factory=lambda: {"stove"})
    feedback: dict[str, float] = field(default_factory=dict)  # recipe_id -> mean rating in [-1, 1]


def slot_shares(slots: list[str]) -> dict[str, float]:
    raw = {s: SLOT_SHARE.get(s, 0.25) for s in slots}
    total = sum(raw.values())
    return {s: v / total for s, v in raw.items()}


def feasible_candidates(snapshot: CatalogSnapshot, policy: PlanningPolicy, prefs: Preferences) -> tuple[dict[str, list[DerivedRecipe]], dict]:
    by_slot: dict[str, list[DerivedRecipe]] = {s: [] for s in prefs.slots}
    stats = {"total": len(snapshot.recipes), "blocked_by_constraints": 0, "blocked_by_equipment": 0}
    for r in snapshot.recipes.values():
        if check_recipe(r, policy.hard):
            stats["blocked_by_constraints"] += 1
            continue
        if not set(r.equipment) <= prefs.equipment:
            stats["blocked_by_equipment"] += 1
            continue
        for slot in r.meal_types:
            if slot in by_slot:
                by_slot[slot].append(r)
    return by_slot, stats


def score_recipe(r: DerivedRecipe, slot: str, prefs: Preferences, policy: PlanningPolicy, shares: dict[str, float]) -> tuple[float, list[str]]:
    s = 0.0
    why: list[str] = []
    liked = len(prefs.liked_cuisines & set(r.cultural_tags))
    if liked:
        s += min(liked, 2) * 1.0
        why.append("matches cuisines you like")
    if r.food_ids & prefs.disliked_food_ids:
        s -= 3.0
    fb = prefs.feedback.get(r.id)
    if fb:
        s += 1.5 * fb
        if fb > 0:
            why.append("you rated this well before")
    n = r.nutrients
    goals = prefs.goals
    if "reduce_sodium" in goals:
        s -= n["sodium_mg"] / 600
    if "more_protein" in goals:
        s += n["protein_g"] / 25
        if n["protein_g"] >= 20:
            why.append("good protein source")
    if "more_vegetables" in goals:
        s += r.veg_servings * 0.6
        if r.veg_servings >= 1.5:
            why.append("plenty of vegetables")
    if "more_fiber" in goals or "manage_blood_sugar" in goals:
        s += n["fiber_g"] / 8
        if n["fiber_g"] >= 8:
            why.append("high in fiber")
    if "manage_blood_sugar" in goals:
        s -= n["carbs_g"] / 60
    if "reduce_added_sugar" in goals and "added_sugar" in r.tags:
        s -= 2.0
    if "weight_management" in goals and not policy.ignore_weight_goals:
        s += n["fiber_g"] / 10 + n["protein_g"] / 40  # satiety, never a deficit
    if prefs.max_prep_minutes and r.prep_minutes > prefs.max_prep_minutes:
        s -= 1.5
    elif r.prep_minutes <= 15:
        why.append("quick to make")
    if prefs.budget_per_day and r.cost is not None:
        share = prefs.budget_per_day * shares[slot]
        over = max(0.0, r.cost - share) / share
        weight = 3.0 if "budget_friendly" in goals else 2.0
        s -= weight * over
        if over == 0:
            why.append("fits your budget")
    target = (policy.targets.kcal_min + policy.targets.kcal_max) / 2 * shares[slot]
    s -= abs(n["kcal"] - target) / max(target, 1.0)
    return s, why


def _best_factor(meals: list[DerivedRecipe], policy: PlanningPolicy) -> tuple[float, float] | None:
    """Pick a uniform portion factor that keeps every hard limit; returns (factor, kcal_penalty)."""
    base = day_totals([(r, 1.0) for r in meals])["kcal"] or 1.0
    lo, hi = policy.targets.kcal_min, policy.targets.kcal_max
    mid = (lo + hi) / 2
    ideal = mid / base
    for f in sorted(PORTION_FACTORS, key=lambda x: (abs(x - ideal), x)):
        if any(check_recipe(r, policy.hard, f) for r in meals):
            continue
        if check_day([(r, f) for r in meals], policy.hard):
            continue
        kcal = base * f
        penalty = abs(kcal - mid) / mid * 3 + (2.0 if not lo <= kcal <= hi else 0.0)
        return f, penalty
    return None


def _min_target_penalty(meals: list[DerivedRecipe], f: float, policy: PlanningPolicy) -> float:
    totals = day_totals([(r, f) for r in meals])
    pen = 0.0
    for k, (v, _) in policy.targets.per_day_min.items():
        if totals.get(k, 0.0) < v:
            pen += (v - totals[k]) / v * 2
    return pen


def _ingredient_swaps(r: DerivedRecipe, snapshot: CatalogSnapshot, policy: PlanningPolicy, prefs: Preferences) -> list[dict]:
    out = []
    for sw in snapshot.swaps:
        if sw["from"] in r.food_ids and sw["to"] not in r.food_ids:
            to_food = snapshot.foods.get(sw["to"])
            if not to_food or validate_food_for_user(to_food, policy.hard) or sw["to"] in prefs.disliked_food_ids:
                continue
            out.append({"from": snapshot.food_name(sw["from"]), "to": snapshot.food_name(sw["to"]), "reason": sw["reason"]})
    return out[:2]


def _present_meal(slot: str, r: DerivedRecipe, f: float, snapshot, policy, prefs, why, alternatives) -> dict:
    n = display(scale(r.nutrients, f))
    if policy.hide_calorie_numbers:
        n.pop("kcal", None)
    return {
        "slot": slot,
        "recipe_id": r.id,
        "recipe_version": r.version,
        "name": r.name,
        "portion_factor": f,
        "portion_note": "listed recipe amounts" if f == 1.0 else f"{f:g} x the listed recipe amounts",
        "ingredients": [
            {
                "food_id": i["food_id"],
                "name": snapshot.food_name(i["food_id"]),
                "servings": round(i["servings"] * f, 2),
                "approx_g": int(round(snapshot.foods[i["food_id"]]["serving_g"] * i["servings"] * f)),
            }
            for i in r.ingredients
        ],
        "steps": r.steps,
        "prep_minutes": r.prep_minutes,
        "nutrients_estimate": n,
        "data_coverage": r.coverage,
        "cost_estimate": round(r.cost * f) if r.cost is not None else None,
        "cultural_tags": r.cultural_tags,
        "why": sorted(set(why))[:3],
        "substitutions": alternatives,
        "ingredient_swaps": _ingredient_swaps(r, snapshot, policy, prefs),
    }


def generate_plan(snapshot: CatalogSnapshot, policy: PlanningPolicy, prefs: Preferences, start: date, days: int) -> dict:
    if policy.blocked_reason:
        raise PlanInfeasible(policy.blocked_reason)
    shares = slot_shares(prefs.slots)
    by_slot, stats = feasible_candidates(snapshot, policy, prefs)
    empty_slots = [s for s, c in by_slot.items() if not c]
    if empty_slots:
        raise PlanInfeasible(
            f"No approved recipes fit all of your constraints for: {', '.join(empty_slots)}. "
            "Try relaxing a preference (not a medical restriction), or ask your dietitian to review."
        )

    scored = {
        slot: {r.id: score_recipe(r, slot, prefs, policy, shares) for r in cands}
        for slot, cands in by_slot.items()
    }
    usage: dict[str, int] = {}
    prev_ids: set[str] = set()
    out_days = []
    for d in range(days):
        day_date = start + timedelta(days=d)

        def adj(slot: str, r: DerivedRecipe) -> float:
            return scored[slot][r.id][0] - 1.2 * usage.get(r.id, 0) - (2.5 if r.id in prev_ids else 0.0)

        ranked = {slot: sorted(by_slot[slot], key=lambda r: (-adj(slot, r), r.id)) for slot in prefs.slots}
        best = None
        for combo in itertools.product(*(ranked[s][:TOP_K] for s in prefs.slots)):
            if len({r.id for r in combo}) < len(combo):
                continue
            fit = _best_factor(list(combo), policy)
            if fit is None:
                continue
            f, kcal_pen = fit
            total = sum(adj(s, r) for s, r in zip(prefs.slots, combo)) - kcal_pen - _min_target_penalty(list(combo), f, policy)
            if best is None or total > best[0]:
                best = (total, combo, f)
        if best is None:
            raise PlanInfeasible(
                f"Couldn't build {day_date.isoformat()} within your daily limits using the approved recipes. "
                "Your dietitian may need to review the constraints."
            )
        _, combo, f = best
        meals = []
        for slot, r in zip(prefs.slots, combo):
            alts = []
            for cand in ranked[slot]:
                if cand.id == r.id or cand.id in {x.id for x in combo}:
                    continue
                swapped = [cand if x.id == r.id else x for x in combo]
                if check_recipe(cand, policy.hard, f) or check_day([(x, f) for x in swapped], policy.hard):
                    continue
                alts.append({"recipe_id": cand.id, "name": cand.name})
                if len(alts) == 2:
                    break
            meals.append(_present_meal(slot, r, f, snapshot, policy, prefs, scored[slot][r.id][1], alts))
            usage[r.id] = usage.get(r.id, 0) + 1
        totals = day_totals([(r, f) for r in combo])
        shown = display(totals)
        if policy.hide_calorie_numbers:
            shown.pop("kcal", None)
        costs = [m["cost_estimate"] for m in meals]
        out_days.append({
            "date": day_date.isoformat(),
            "meals": meals,
            "totals_estimate": shown,
            "within_energy_range": policy.targets.kcal_min <= totals["kcal"] <= policy.targets.kcal_max,
            "cost_estimate": sum(costs) if None not in costs else None,
        })
        prev_ids = {r.id for r in combo}

    targets = policy.targets.summary()
    if policy.hide_calorie_numbers:
        targets.pop("kcal_range", None)
    return {
        "start_date": start.isoformat(),
        "days": out_days,
        "targets": targets,
        "hard_constraints": policy.hard.summary(),
        "notices": policy.notices,
        "conservative_flags": sorted(policy.conservative_flags),
        "uncertainty_note": UNCERTAINTY_NOTE,
        "candidate_stats": stats,
        "planner_version": PLANNER_VERSION,
    }


def regenerate_day_with_swap(plan: dict, day_index: int, slot: str, new_recipe: DerivedRecipe,
                             snapshot: CatalogSnapshot, policy: PlanningPolicy, prefs: Preferences) -> dict:
    """User adjustment: replace one meal; the whole day must still satisfy every hard constraint."""
    day = plan["days"][day_index]
    current = [snapshot.recipes[m["recipe_id"]] for m in day["meals"]]
    idx = next(i for i, m in enumerate(day["meals"]) if m["slot"] == slot)
    if slot not in new_recipe.meal_types:
        raise PlanInfeasible(f"{new_recipe.name} isn't suitable for {slot}.")
    problems = check_recipe(new_recipe, policy.hard)
    if problems:
        raise PlanInfeasible(f"{new_recipe.name} conflicts with your constraints: " + "; ".join(p["detail"] for p in problems))
    if not set(new_recipe.equipment) <= prefs.equipment:
        raise PlanInfeasible(f"{new_recipe.name} needs equipment you haven't listed: {', '.join(new_recipe.equipment)}")
    current[idx] = new_recipe
    fit = _best_factor(current, policy)
    if fit is None:
        raise PlanInfeasible("That swap would break one of your daily limits.")
    f = fit[0]
    shares = slot_shares(prefs.slots)
    _, why = score_recipe(new_recipe, slot, prefs, policy, shares)
    new_meals = []
    for m, r in zip(day["meals"], current):
        _, w = score_recipe(r, m["slot"], prefs, policy, shares)
        alts = m["substitutions"] if r.id == m["recipe_id"] else []
        new_meals.append(_present_meal(m["slot"], r, f, snapshot, policy, prefs, why if r is new_recipe else w, alts))
    totals = day_totals([(r, f) for r in current])
    shown = display(totals)
    if policy.hide_calorie_numbers:
        shown.pop("kcal", None)
    costs = [m["cost_estimate"] for m in new_meals]
    plan["days"][day_index] = {
        **day,
        "meals": new_meals,
        "totals_estimate": shown,
        "within_energy_range": policy.targets.kcal_min <= totals["kcal"] <= policy.targets.kcal_max,
        "cost_estimate": sum(costs) if None not in costs else None,
    }
    return plan
