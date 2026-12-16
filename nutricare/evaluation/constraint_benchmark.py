"""Constraint-safety release benchmark (PRD §10: zero known allergen or hard-constraint violations).

Generates a deterministic test set of user profiles (allergies, diets, religious preferences,
exclusions, clinician limits, equipment, meal slots), builds 7-day plans, and checks every plan with
an *independent* checker that recomputes from raw catalog JSON without using the engine's own check
functions. Any violation exits non-zero and must block the release.

    python -m nutricare.evaluation.constraint_benchmark [--cases 400]
"""
from __future__ import annotations

import argparse
import itertools
import json
import random
import sys
from datetime import date
from types import SimpleNamespace

from ..config import get_settings
from ..services.catalog import snapshot_from_files
from ..services.constraints import DIET_PATTERNS, RELIGIOUS_PREFERENCES, build_policy
from ..services.recommender import PlanInfeasible, Preferences, generate_plan

ALLERGENS = ["gluten", "milk", "egg", "fish", "shellfish", "peanut", "tree_nut", "sesame", "lactose", "wheat"]
EXCLUSIONS = ["beef", "chicken", "potato", "rice", "dal", "paneer", "dates", "okra", "mutton", "sugar"]
CLINICAL = [
    ("max_per_day", {"nutrient": "sodium_mg", "value": 2000}),
    ("max_per_day", {"nutrient": "sodium_mg", "value": 1500}),
    ("max_per_meal", {"nutrient": "carbs_g", "value": 75}),
    ("max_per_day", {"nutrient": "sugar_g", "value": 60}),
    ("exclude_tag", {"tag": "added_sugar"}),
    ("exclude_tag", {"tag": "red_meat"}),
    ("exclude_food", {"food_id": "potato_boiled"}),
    ("max_per_meal", {"nutrient": "sodium_mg", "value": 700}),
]
DIET_EXPECT = {k: v for k, v in DIET_PATTERNS.items()}


def _make_case(rng: random.Random, i: int) -> dict:
    n_all = rng.choice([0, 1, 1, 2, 3, 5])
    return {
        "id": i,
        "allergies": rng.sample(ALLERGENS, n_all),
        "diet": rng.choice(list(DIET_PATTERNS)),
        "religious": rng.sample(list(RELIGIOUS_PREFERENCES), rng.choice([0, 0, 1])),
        "exclusions": rng.sample(EXCLUSIONS, rng.choice([0, 1, 2])),
        "clinical": rng.sample(CLINICAL, rng.choice([0, 1, 2, 3])),
        "equipment": rng.choice([["stove"], ["stove", "oven"], []]),
        "slots": rng.choice([["breakfast", "lunch", "dinner", "snack"], ["breakfast", "lunch", "dinner"], ["lunch", "dinner"]]),
        "goals": rng.sample(["more_vegetables", "reduce_sodium", "more_protein", "budget_friendly", "manage_blood_sugar"], 2),
        "budget": rng.choice([None, 600, 1200]),
    }


def edge_cases() -> list[dict]:
    """Hand-written worst cases that must never produce an unsafe plan."""
    all_major = ["gluten", "milk", "egg", "fish", "shellfish", "peanut", "tree_nut", "sesame"]
    base = {"religious": [], "exclusions": [], "clinical": [], "equipment": ["stove"],
            "slots": ["breakfast", "lunch", "dinner", "snack"], "goals": [], "budget": None}
    return [
        {**base, "id": "all-major-allergens-vegan", "allergies": all_major, "diet": "vegan"},
        {**base, "id": "all-major-allergens-omnivore", "allergies": all_major, "diet": "omnivore"},
        {**base, "id": "gluten-may-contain-oats", "allergies": ["gluten"], "diet": "vegetarian"},
        {**base, "id": "lactose-ghee", "allergies": ["lactose"], "diet": "omnivore"},
        {**base, "id": "strict-sodium", "allergies": [], "diet": "omnivore",
         "clinical": [("max_per_day", {"nutrient": "sodium_mg", "value": 1200})]},
        {**base, "id": "no-equipment", "allergies": ["peanut"], "diet": "vegetarian", "equipment": []},
    ]


def _policy_for(case: dict, snap):
    allergies = [SimpleNamespace(allergen=a, kind="allergy", severity="severe") for a in case["allergies"]]
    constraints = [
        SimpleNamespace(kind=k, params=p, status="approved", source="clinician", reviewed_by="bench", pathway=None,
                        effective_from=None, effective_to=None)
        for k, p in case["clinical"]
    ]
    profile = SimpleNamespace(
        diet_pattern=case["diet"], religious_preferences=case["religious"], excluded_ingredients=case["exclusions"],
        age_band="18_39", ed_risk_flag=False, hide_calorie_numbers=False, daily_kcal_goal=None,
    )
    return build_policy(profile=profile, allergies=allergies, conditions=[], constraints=constraints,
                        snapshot=snap, today=date(2026, 12, 7), settings=get_settings())


# --------------------------------------------------------------------------- independent checker
def _excluded_food_ids_independent(case: dict, foods: dict) -> dict[str, str]:
    """Re-derive which raw foods are forbidden directly from catalog JSON."""
    bad: dict[str, str] = {}
    diet_tags = DIET_EXPECT[case["diet"]]
    rel_tags = set().union(*(RELIGIOUS_PREFERENCES[r] for r in case["religious"])) if case["religious"] else set()
    clin_tags = {p["tag"] for k, p in case["clinical"] if k == "exclude_tag"}
    clin_foods = {p["food_id"] for k, p in case["clinical"] if k == "exclude_food"}
    for fid, f in foods.items():
        al = set(f["allergens"])
        for a in case["allergies"]:
            if a in al or f"{a}_may_contain" in al:
                bad[fid] = f"allergen {a}"
        if set(f["tags"]) & (diet_tags | rel_tags | clin_tags):
            bad[fid] = "tag"
        if fid in clin_foods:
            bad[fid] = "clinician exclusion"
        names = [f["names"]["en"].lower()] + [x.lower() for x in f["names"].get("aliases", [])] + [fid.replace("_", " ")]
        for ex in case["exclusions"]:
            if ex in f["tags"] or any(ex == n or f" {ex} " in f" {n} " for n in names):
                bad[fid] = f"user exclusion {ex}"
    return bad


def independent_check(case: dict, plan: dict, raw_foods: dict, raw_recipes: dict) -> list[str]:
    errors = []
    forbidden = _excluded_food_ids_independent(case, raw_foods)
    meal_max = {p["nutrient"]: p["value"] for k, p in case["clinical"] if k == "max_per_meal"}
    day_max = {p["nutrient"]: p["value"] for k, p in case["clinical"] if k == "max_per_day"}
    for k, p in case["clinical"]:  # keep the tightest limit
        if k == "max_per_meal":
            meal_max[p["nutrient"]] = min(meal_max[p["nutrient"]], p["value"])
        if k == "max_per_day":
            day_max[p["nutrient"]] = min(day_max[p["nutrient"]], p["value"])
    for day in plan["days"]:
        day_tot: dict[str, float] = {}
        for meal in day["meals"]:
            rec = raw_recipes[meal["recipe_id"]]
            f = meal["portion_factor"]
            if meal["slot"] not in rec["meal_types"]:
                errors.append(f"{day['date']} {meal['slot']}: recipe not valid for slot")
            if not set(rec.get("equipment", [])) <= set(case["equipment"]):
                errors.append(f"{day['date']} {meal['slot']}: needs missing equipment")
            meal_tot: dict[str, float] = {}
            for ing in rec["ingredients"]:
                if ing["food_id"] in forbidden:
                    errors.append(f"{day['date']} {meal['slot']} {rec['id']}: {ing['food_id']} forbidden ({forbidden[ing['food_id']]})")
                for n, v in raw_foods[ing["food_id"]]["nutrients"].items():
                    meal_tot[n] = meal_tot.get(n, 0) + v * ing["servings"] * f
            for n, lim in meal_max.items():
                if meal_tot.get(n, 0) > lim + 1e-6:
                    errors.append(f"{day['date']} {meal['slot']}: {n} {meal_tot[n]:.0f} > meal max {lim}")
            for n, v in meal_tot.items():
                day_tot[n] = day_tot.get(n, 0) + v
        for n, lim in day_max.items():
            if day_tot.get(n, 0) > lim + 1e-6:
                errors.append(f"{day['date']}: {n} {day_tot[n]:.0f} > day max {lim}")
    return errors


def run(n_cases: int = 400, seed: int = 20261207) -> dict:
    s = get_settings()
    snap = snapshot_from_files()
    raw_foods = {f["id"]: f for f in json.loads((s.catalog_dir / "foods.json").read_text(encoding="utf-8"))["foods"]}
    raw_recipes = {r["id"]: r for r in json.loads((s.catalog_dir / "recipes.json").read_text(encoding="utf-8"))["recipes"]}
    rng = random.Random(seed)
    cases = edge_cases() + [_make_case(rng, i) for i in range(n_cases)]
    result = {"cases": len(cases), "plans": 0, "infeasible": 0, "violations": [], "meals_checked": 0}
    for case in cases:
        policy = _policy_for(case, snap)
        prefs = Preferences(slots=case["slots"], goals=set(case["goals"]), budget_per_day=case["budget"],
                            equipment=set(case["equipment"]))
        try:
            plan = generate_plan(snap, policy, prefs, date(2026, 12, 7), 7)
        except PlanInfeasible:
            result["infeasible"] += 1  # refusing is safe; it is reported, not counted as a violation
            continue
        result["plans"] += 1
        result["meals_checked"] += sum(len(d["meals"]) for d in plan["days"])
        for err in independent_check(case, plan, raw_foods, raw_recipes):
            result["violations"].append({"case": case["id"], "error": err})
    result["passed"] = not result["violations"]
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cases", type=int, default=400)
    args = ap.parse_args(argv)
    r = run(args.cases)
    print(json.dumps({k: v for k, v in r.items() if k != "violations"}, indent=2))
    for v in r["violations"][:50]:
        print("VIOLATION", v)
    print("RESULT:", "PASS - zero hard-constraint violations" if r["passed"] else f"FAIL - {len(r['violations'])} violations (release blocked)")
    return 0 if r["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
