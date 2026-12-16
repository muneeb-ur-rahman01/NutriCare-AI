"""Deterministic hard-constraint engine (FR-04, PRD §7).

Everything here is plain Python with no model in the loop. Hard constraints are evaluated
*before* any generative step, and a finished plan is re-validated from scratch afterwards.
User preference ranking can never relax anything defined here.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from .catalog import CatalogSnapshot, DerivedRecipe
from .nutrition import ALLERGEN_VOCAB, NUTRIENTS, add, empty, scale

ENGINE_VERSION = "constraint-engine-1.0.0"

DIET_PATTERNS: dict[str, set[str]] = {
    "omnivore": set(),
    "pescatarian": {"meat", "poultry"},
    "vegetarian": {"meat", "poultry", "fish", "seafood"},  # lacto-ovo
    "lacto_vegetarian": {"meat", "poultry", "fish", "seafood", "egg"},
    "vegan": {"animal_product"},
}
RELIGIOUS_PREFERENCES: dict[str, set[str]] = {
    "halal": {"pork", "alcohol"},
    "no_pork": {"pork"},
    "no_beef": {"beef"},
    "no_alcohol": {"alcohol"},
}

SUPPORTED_PATHWAYS = {"type2_diabetes", "hypertension"}
HIGH_RISK_CONDITIONS = {
    "pregnancy", "breastfeeding", "chronic_kidney_disease", "type1_diabetes",
    "diabetes_on_insulin_or_sulfonylurea", "eating_disorder_history", "liver_disease",
    "heart_failure",
}
# Without clinician-approved constraints these contexts block plan generation entirely,
# because a general plan could itself be harmful (e.g., potassium/fluid in kidney disease).
BLOCKING_WITHOUT_CLINICIAN = {"chronic_kidney_disease", "heart_failure"}
UNVERIFIABLE_ALLERGENS = {"mustard", "celery"}  # often hidden in uncounted spice blends

RESTRICTIVE_KINDS = {"exclude_food", "exclude_tag", "exclude_allergen", "max_per_meal", "max_per_day"}
TARGET_KINDS = {"min_per_day", "kcal_range_per_day"}
CONSTRAINT_KINDS = RESTRICTIVE_KINDS | TARGET_KINDS


@dataclass
class HardConstraints:
    excluded_allergens: dict[str, str] = field(default_factory=dict)  # allergen -> provenance label
    excluded_food_ids: dict[str, str] = field(default_factory=dict)
    excluded_tags: dict[str, str] = field(default_factory=dict)
    per_meal_max: dict[str, tuple[float, str]] = field(default_factory=dict)
    per_day_max: dict[str, tuple[float, str]] = field(default_factory=dict)

    def tighten_max(self, scope: str, nutrient: str, value: float, label: str) -> None:
        bucket = self.per_meal_max if scope == "meal" else self.per_day_max
        if nutrient not in bucket or value < bucket[nutrient][0]:
            bucket[nutrient] = (float(value), label)

    def summary(self) -> dict:
        return {
            "excluded_allergens": self.excluded_allergens,
            "excluded_foods": self.excluded_food_ids,
            "excluded_tags": self.excluded_tags,
            "per_meal_max": {k: {"value": v, "source": s} for k, (v, s) in self.per_meal_max.items()},
            "per_day_max": {k: {"value": v, "source": s} for k, (v, s) in self.per_day_max.items()},
        }


@dataclass
class Targets:
    kcal_min: float
    kcal_max: float
    kcal_source: str
    per_day_min: dict[str, tuple[float, str]] = field(default_factory=dict)
    therapeutic: bool = False

    def summary(self) -> dict:
        return {
            "kcal_range": [self.kcal_min, self.kcal_max], "kcal_source": self.kcal_source,
            "per_day_min": {k: {"value": v, "source": s} for k, (v, s) in self.per_day_min.items()},
            "therapeutic": self.therapeutic,
        }


@dataclass
class PlanningPolicy:
    hard: HardConstraints
    targets: Targets
    notices: list[dict] = field(default_factory=list)
    conservative_flags: set[str] = field(default_factory=set)
    blocked_reason: str | None = None
    hide_calorie_numbers: bool = False
    ignore_weight_goals: bool = False

    def notice(self, code: str, message: str) -> None:
        if not any(n["code"] == code and n["message"] == message for n in self.notices):
            self.notices.append({"code": code, "message": message})


# ----------------------------------------------------------------------------- helpers
def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", " ", s.lower()).strip()


def resolve_term(term: str, snapshot: CatalogSnapshot) -> tuple[str, set[str]]:
    """Map a free-text exclusion to ("allergen"|"tag"|"foods"|"none", values)."""
    t = _norm(term).replace(" ", "_")
    if t in ALLERGEN_VOCAB:
        return "allergen", {t}
    all_tags = {tag for f in snapshot.foods.values() for tag in f["tags"]}
    if t in all_tags:
        return "tag", {t}
    needle = _norm(term)
    matches = set()
    for f in snapshot.foods.values():
        names = [f["id"].replace("_", " "), f["names"].get("en", ""), f["names"].get("ur", "")]
        names += f["names"].get("aliases", [])
        for name in names:
            n = _norm(name)
            if n and (n == needle or re.search(rf"\b{re.escape(needle)}\b", n)):
                matches.add(f["id"])
                break
    return ("foods", matches) if matches else ("none", set())


def _is_effective(c, today: date) -> bool:
    if c.status in ("rejected", "retired"):
        return False
    if c.effective_from and c.effective_from > today:
        return False
    if c.effective_to and c.effective_to < today:
        return False
    return True


def _label(c) -> str:
    who = {"clinician": "clinician", "care_plan_import": "imported care plan", "user_reported": "you"}.get(c.source, c.source)
    status = "" if c.status == "approved" else " (awaiting clinician review)"
    return f"{c.kind} from {who}{status}"


# ----------------------------------------------------------------------------- policy
def build_policy(*, profile, allergies, conditions, constraints, snapshot: CatalogSnapshot,
                 today: date, settings) -> PlanningPolicy:
    hard = HardConstraints()
    lo, hi = settings.default_kcal_range
    policy = PlanningPolicy(hard=hard, targets=Targets(lo, hi, "general reference range (not a personal target)"))

    # 1. Allergies and intolerances: always hard, whatever their severity.
    for a in allergies:
        kind, values = resolve_term(a.allergen, snapshot)
        label = f"your {a.kind}: {a.allergen}"
        if kind == "allergen":
            for v in values:
                hard.excluded_allergens[v] = label
                if v in UNVERIFIABLE_ALLERGENS:
                    policy.notice("unverifiable_allergen", f"Recipes use spices 'to taste'. Check spice blends and packaged masalas for {v}; the app cannot verify them.")
        elif kind == "tag":
            for v in values:
                hard.excluded_tags[v] = label
        elif kind == "foods":
            for v in values:
                hard.excluded_food_ids[v] = label
        else:
            policy.notice("unrecognized_allergen", f"'{a.allergen}' doesn't match anything in our food list, so we can't check it automatically. Check labels and confirm with your clinician.")
        if a.severity in ("severe", "anaphylaxis"):
            policy.conservative_flags.add("severe_allergy")

    # 2. Dietary pattern, religious/cultural preferences (only if volunteered), explicit exclusions.
    for tag in DIET_PATTERNS.get(profile.diet_pattern, set()):
        hard.excluded_tags[tag] = f"your {profile.diet_pattern} diet"
    for pref in profile.religious_preferences or []:
        for tag in RELIGIOUS_PREFERENCES.get(pref, set()):
            hard.excluded_tags[tag] = f"your preference: {pref}"
    for term in profile.excluded_ingredients or []:
        kind, values = resolve_term(term, snapshot)
        target = {"allergen": hard.excluded_allergens, "tag": hard.excluded_tags, "foods": hard.excluded_food_ids}.get(kind)
        if target is None:
            policy.notice("unrecognized_exclusion", f"'{term}' doesn't match a food in our list; nothing was excluded for it.")
            continue
        for v in values:
            target[v] = f"you excluded {term}"

    # 3. High-risk context and conservative flows.
    codes = {c.code for c in conditions}
    high_risk = codes & HIGH_RISK_CONDITIONS
    if profile.age_band == "under_18":
        high_risk.add("minor")
    if profile.ed_risk_flag or "eating_disorder_history" in codes:
        policy.conservative_flags.add("eating_disorder_risk")
        policy.hide_calorie_numbers = True
        policy.ignore_weight_goals = True
    if profile.hide_calorie_numbers:
        policy.hide_calorie_numbers = True
    if high_risk & {"minor", "pregnancy", "breastfeeding"}:
        policy.ignore_weight_goals = True
    policy.conservative_flags |= high_risk

    # 4. Care-plan constraints with provenance. Restrictions apply immediately (they can only make the
    #    plan more conservative); numeric targets apply only once a clinician has approved them.
    approved_clinical = False
    for c in constraints:
        if not _is_effective(c, today):
            continue
        p = c.params or {}
        label = _label(c)
        if c.kind in RESTRICTIVE_KINDS:
            if c.kind == "exclude_food":
                hard.excluded_food_ids[p["food_id"]] = label
            elif c.kind == "exclude_tag":
                hard.excluded_tags[p["tag"]] = label
            elif c.kind == "exclude_allergen":
                hard.excluded_allergens[p["allergen"]] = label
            elif c.kind == "max_per_meal":
                hard.tighten_max("meal", p["nutrient"], p["value"], label)
            elif c.kind == "max_per_day":
                hard.tighten_max("day", p["nutrient"], p["value"], label)
            if c.status == "approved":
                approved_clinical = True
        elif c.kind in TARGET_KINDS:
            if c.status != "approved" or (not c.reviewed_by and c.source != "clinician"):
                policy.notice("target_pending_review", f"A {c.kind} target is waiting for clinician approval and is not used yet.")
                continue
            if c.pathway and c.pathway not in SUPPORTED_PATHWAYS:
                policy.notice("pathway_unsupported", f"Care pathway '{c.pathway}' isn't supported in this release; its target was not applied.")
                continue
            approved_clinical = True
            if c.kind == "kcal_range_per_day":
                policy.targets = Targets(float(p["min"]), float(p["max"]), label, policy.targets.per_day_min, True)
            else:
                policy.targets.per_day_min[p["nutrient"]] = (float(p["value"]), label)
                policy.targets.therapeutic = True

    # 5. Missing context: ask for clinician input instead of inventing a therapeutic target.
    if high_risk and not approved_clinical:
        nice = ", ".join(sorted(h.replace("_", " ") for h in high_risk))
        policy.notice("clinician_input_required", f"You've told us about: {nice}. We'll show general healthy-eating ideas only, without personal targets, until your clinician or dietitian reviews your plan.")
        blocking = high_risk & BLOCKING_WITHOUT_CLINICIAN
        if blocking:
            policy.blocked_reason = (
                "Meal plans for " + ", ".join(sorted(b.replace("_", " ") for b in blocking))
                + " need nutrition limits from your clinician or dietitian first (for example potassium, fluid or protein). "
                "Please ask them to add your care-plan constraints."
            )

    # 6. User calorie goal (bounded, and ignored in conservative flows).
    if profile.daily_kcal_goal and not policy.targets.therapeutic:
        if policy.ignore_weight_goals or high_risk:
            policy.notice("goal_not_applied", "Your calorie goal isn't used in your current plan; a clinician can set a suitable target with you.")
        else:
            goal = max(settings.min_daily_kcal_user_goal, min(settings.max_daily_kcal_user_goal, profile.daily_kcal_goal))
            policy.targets = Targets(goal * 0.9, goal * 1.1, "your calorie goal", policy.targets.per_day_min, False)
    return policy


# ----------------------------------------------------------------------------- checks
def check_recipe(recipe: DerivedRecipe, hard: HardConstraints, factor: float = 1.0) -> list[dict]:
    v: list[dict] = []
    if "__unverified__" in recipe.allergens:
        v.append({"rule": "unverifiable_ingredient", "detail": "recipe has an ingredient outside the approved catalog"})
    for allergen, src in hard.excluded_allergens.items():
        if allergen in recipe.allergens or f"{allergen}_may_contain" in recipe.allergens:
            v.append({"rule": "allergen", "detail": allergen, "source": src})
    for fid in recipe.food_ids & hard.excluded_food_ids.keys():
        v.append({"rule": "excluded_food", "detail": fid, "source": hard.excluded_food_ids[fid]})
    for tag in recipe.tags & hard.excluded_tags.keys():
        v.append({"rule": "excluded_tag", "detail": tag, "source": hard.excluded_tags[tag]})
    n = scale(recipe.nutrients, factor)
    for nutrient, (limit, src) in hard.per_meal_max.items():
        if n.get(nutrient, 0.0) > limit + 1e-9:
            v.append({"rule": "per_meal_max", "detail": f"{nutrient} {n[nutrient]:.0f} > {limit:.0f}", "source": src})
    return v


def day_totals(meals: list[tuple[DerivedRecipe, float]]) -> dict[str, float]:
    total = empty()
    for r, f in meals:
        total = add(total, scale(r.nutrients, f))
    return total


def check_day(meals: list[tuple[DerivedRecipe, float]], hard: HardConstraints) -> list[dict]:
    totals = day_totals(meals)
    return [
        {"rule": "per_day_max", "detail": f"{k} {totals[k]:.0f} > {lim:.0f}", "source": src}
        for k, (lim, src) in hard.per_day_max.items()
        if totals.get(k, 0.0) > lim + 1e-9
    ]


def validate_plan(plan: dict, hard: HardConstraints, snapshot: CatalogSnapshot) -> dict:
    """Independent re-check of a finished plan, recomputed from the catalog (defence in depth)."""
    violations: list[dict] = []
    checks = 0
    for day in plan["days"]:
        meals = []
        for m in day["meals"]:
            r = snapshot.recipes.get(m["recipe_id"])
            if r is None:
                violations.append({"date": day["date"], "slot": m["slot"], "rule": "unknown_recipe", "detail": m["recipe_id"]})
                continue
            for v in check_recipe(r, hard, m["portion_factor"]):
                violations.append({"date": day["date"], "slot": m["slot"], **v})
            checks += 1
            meals.append((r, m["portion_factor"]))
        for v in check_day(meals, hard):
            violations.append({"date": day["date"], **v})
        checks += 1
    return {"passed": not violations, "violations": violations, "checks": checks, "engine_version": ENGINE_VERSION}


def validate_food_for_user(food: dict, hard: HardConstraints) -> list[str]:
    """Used for ingredient swaps and meal logging."""
    problems = []
    for a in hard.excluded_allergens:
        if a in food["allergens"] or f"{a}_may_contain" in food["allergens"]:
            problems.append(f"contains {a}")
    if food["id"] in hard.excluded_food_ids:
        problems.append("excluded food")
    for t in set(food["tags"]) & hard.excluded_tags.keys():
        problems.append(f"excluded: {t}")
    return problems


__all__ = [
    "NUTRIENTS", "ENGINE_VERSION", "CONSTRAINT_KINDS", "RESTRICTIVE_KINDS", "TARGET_KINDS",
    "SUPPORTED_PATHWAYS", "HIGH_RISK_CONDITIONS", "DIET_PATTERNS", "RELIGIOUS_PREFERENCES",
    "HardConstraints", "Targets", "PlanningPolicy", "build_policy", "check_recipe", "check_day",
    "validate_plan", "validate_food_for_user", "resolve_term", "day_totals",
]
