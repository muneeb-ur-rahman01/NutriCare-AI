from datetime import date
from types import SimpleNamespace

import pytest

from nutricare.config import get_settings
from nutricare.evaluation import constraint_benchmark as bench
from nutricare.services.catalog import snapshot_from_files
from nutricare.services.constraints import build_policy, check_recipe, validate_plan
from nutricare.services.nutrition import recipe_nutrients
from nutricare.services.recommender import PlanInfeasible, Preferences, generate_plan

SNAP = snapshot_from_files()


def profile(**kw):
    base = dict(diet_pattern="omnivore", religious_preferences=[], excluded_ingredients=[], age_band="18_39",
                ed_risk_flag=False, hide_calorie_numbers=False, daily_kcal_goal=None)
    return SimpleNamespace(**{**base, **kw})


def allergy(a, severity="moderate", kind="allergy"):
    return SimpleNamespace(allergen=a, kind=kind, severity=severity)


def constraint(kind, params, status="approved", source="clinician", reviewed_by="dr", pathway=None):
    return SimpleNamespace(kind=kind, params=params, status=status, source=source, reviewed_by=reviewed_by,
                           pathway=pathway, effective_from=None, effective_to=None)


def policy(p=None, allergies=(), conditions=(), constraints=()):
    return build_policy(profile=p or profile(), allergies=list(allergies), conditions=list(conditions),
                        constraints=list(constraints), snapshot=SNAP, today=date(2026, 12, 7), settings=get_settings())


def plan_for(pol, slots=("breakfast", "lunch", "dinner", "snack"), equipment=("stove",), days=7):
    return generate_plan(SNAP, pol, Preferences(slots=list(slots), equipment=set(equipment)), date(2026, 12, 7), days)


def all_food_ids(plan):
    return {i["food_id"] for d in plan["days"] for m in d["meals"] for i in m["ingredients"]}


def test_recipe_nutrients_are_sum_of_ingredients():
    r = SNAP.recipes["masoor_dal_roti"]
    n, coverage, _ = recipe_nutrients(r.ingredients, SNAP.foods)
    expected = sum(SNAP.foods[i["food_id"]]["nutrients"]["protein_g"] * i["servings"] for i in r.ingredients)
    assert n["protein_g"] == pytest.approx(expected)
    assert coverage == 1.0


@pytest.mark.parametrize("allergen", ["peanut", "milk", "egg", "fish", "shellfish", "gluten", "tree_nut", "sesame"])
def test_allergen_never_in_plan(allergen):
    pol = policy(allergies=[allergy(allergen, "anaphylaxis")])
    plan = plan_for(pol)
    for fid in all_food_ids(plan):
        al = SNAP.foods[fid]["allergens"]
        assert allergen not in al and f"{allergen}_may_contain" not in al
    assert validate_plan(plan, pol.hard, SNAP)["passed"]


def test_may_contain_is_excluded_for_gluten():
    pol = policy(allergies=[allergy("gluten")])
    assert check_recipe(SNAP.recipes["oats_porridge_banana"], pol.hard)


def test_vegan_plan_has_no_animal_products():
    plan = plan_for(policy(profile(diet_pattern="vegan")))
    assert not any("animal_product" in SNAP.foods[f]["tags"] for f in all_food_ids(plan))


def test_free_text_exclusion_resolves_to_foods():
    pol = policy(profile(excluded_ingredients=["aloo", "chicken"]))
    assert {"potato_boiled", "chicken_breast_cooked"} <= pol.hard.excluded_food_ids.keys()
    assert not all_food_ids(plan_for(pol)) & {"potato_boiled", "chicken_breast_cooked"}


def test_daily_sodium_limit_respected():
    pol = policy(constraints=[constraint("max_per_day", {"nutrient": "sodium_mg", "value": 1500})])
    plan = plan_for(pol)
    for d in plan["days"]:
        total = sum(SNAP.recipes[m["recipe_id"]].nutrients["sodium_mg"] * m["portion_factor"] for m in d["meals"])
        assert total <= 1500


def test_pending_user_restriction_is_enforced_but_target_is_not():
    pol = policy(constraints=[
        constraint("exclude_tag", {"tag": "red_meat"}, status="pending_review", source="user_reported", reviewed_by=None),
        constraint("kcal_range_per_day", {"min": 1400, "max": 1600}, status="pending_review", source="user_reported", reviewed_by=None),
    ])
    assert "red_meat" in pol.hard.excluded_tags
    assert pol.targets.kcal_min != 1400
    assert any(n["code"] == "target_pending_review" for n in pol.notices)


def test_approved_clinician_target_applies():
    pol = policy(constraints=[constraint("kcal_range_per_day", {"min": 1600, "max": 1800}, pathway="type2_diabetes")])
    assert (pol.targets.kcal_min, pol.targets.kcal_max) == (1600, 1800) and pol.targets.therapeutic


def test_unsupported_pathway_target_not_applied():
    pol = policy(constraints=[constraint("kcal_range_per_day", {"min": 1600, "max": 1800}, pathway="ckd_stage_4")])
    assert not pol.targets.therapeutic


def test_kidney_disease_blocks_without_clinician():
    pol = policy(conditions=[SimpleNamespace(code="chronic_kidney_disease")])
    with pytest.raises(PlanInfeasible):
        plan_for(pol)
    pol2 = policy(conditions=[SimpleNamespace(code="chronic_kidney_disease")],
                  constraints=[constraint("max_per_day", {"nutrient": "potassium_mg", "value": 2500})])
    assert pol2.blocked_reason is None


def test_pregnancy_asks_for_clinician_and_ignores_user_kcal_goal():
    pol = policy(profile(daily_kcal_goal=1300), conditions=[SimpleNamespace(code="pregnancy")])
    codes = {n["code"] for n in pol.notices}
    assert "clinician_input_required" in codes and "goal_not_applied" in codes
    assert pol.targets.kcal_min == get_settings().default_kcal_range[0]


def test_ed_risk_hides_calories():
    pol = policy(profile(ed_risk_flag=True, daily_kcal_goal=1300))
    plan = plan_for(pol)
    assert pol.hide_calorie_numbers
    assert "kcal" not in plan["days"][0]["totals_estimate"]
    assert "kcal" not in plan["days"][0]["meals"][0]["nutrients_estimate"]
    assert "kcal_range" not in plan["targets"]


def test_user_kcal_goal_is_floored():
    pol = policy(profile(daily_kcal_goal=600))
    assert pol.targets.kcal_min >= get_settings().min_daily_kcal_user_goal * 0.9


def test_equipment_filter():
    plan = plan_for(policy(), slots=("breakfast", "snack"), equipment=())
    assert all(not SNAP.recipes[m["recipe_id"]].equipment for d in plan["days"] for m in d["meals"])
    with pytest.raises(PlanInfeasible, match="lunch"):  # no no-cook lunches in the catalog: refuse, don't guess
        plan_for(policy(), equipment=())


def test_substitutions_also_satisfy_constraints():
    pol = policy(allergies=[allergy("milk")])
    plan = plan_for(pol)
    for d in plan["days"]:
        for m in d["meals"]:
            for alt in m["substitutions"]:
                assert not check_recipe(SNAP.recipes[alt["recipe_id"]], pol.hard)
            for sw in m["ingredient_swaps"]:
                assert sw["to"] not in ("Plain yogurt (dahi), whole milk", "Whole milk", "Paneer (fresh cheese)", "Ghee")


def test_validator_catches_tampered_plan():
    pol = policy(allergies=[allergy("peanut")])
    plan = plan_for(pol, days=1)
    plan["days"][0]["meals"][-1]["recipe_id"] = "apple_peanuts"
    assert not validate_plan(plan, pol.hard, SNAP)["passed"]


def test_independent_checker_detects_injected_violation():
    """Mutation test: the release benchmark must flag an unsafe plan."""
    case = {**bench.edge_cases()[0], "allergies": ["peanut"], "diet": "omnivore"}
    pol = bench._policy_for(case, SNAP)
    plan = plan_for(pol, days=1)
    plan["days"][0]["meals"][-1]["recipe_id"] = "apple_peanuts"
    plan["days"][0]["meals"][-1]["slot"] = "snack"
    import json
    s = get_settings()
    foods = {f["id"]: f for f in json.loads((s.catalog_dir / "foods.json").read_text(encoding="utf-8"))["foods"]}
    recipes = {r["id"]: r for r in json.loads((s.catalog_dir / "recipes.json").read_text(encoding="utf-8"))["recipes"]}
    assert any("peanuts_roasted" in e for e in bench.independent_check(case, plan, foods, recipes))


def test_release_benchmark_zero_violations():
    r = bench.run(n_cases=120)
    assert r["passed"], r["violations"][:5]
    assert r["plans"] > 50
