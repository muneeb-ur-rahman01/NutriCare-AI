"""Deterministic nutrition arithmetic. The LLM never produces nutrient values (PRD §7)."""
from __future__ import annotations

NUTRIENTS = ("kcal", "protein_g", "carbs_g", "fat_g", "fiber_g", "sugar_g", "sodium_mg", "potassium_mg")

ALLERGEN_VOCAB = {
    "gluten", "wheat", "milk", "lactose", "egg", "fish", "shellfish", "crustacean",
    "peanut", "tree_nut", "soy", "sesame", "mustard",
}

# Display rounding so estimates never imply laboratory precision.
_ROUND_TO = {"kcal": 10, "sodium_mg": 10, "potassium_mg": 10}


def empty() -> dict[str, float]:
    return {k: 0.0 for k in NUTRIENTS}


def add(a: dict, b: dict) -> dict[str, float]:
    return {k: float(a.get(k, 0.0)) + float(b.get(k, 0.0)) for k in NUTRIENTS}


def scale(n: dict, factor: float) -> dict[str, float]:
    return {k: float(n.get(k, 0.0)) * factor for k in NUTRIENTS}


def display(n: dict) -> dict[str, float | int]:
    """Round for presentation: kcal/mg to nearest 10, grams to whole numbers."""
    out: dict[str, float | int] = {}
    for k in NUTRIENTS:
        v = float(n.get(k, 0.0))
        step = _ROUND_TO.get(k)
        out[k] = int(round(v / step) * step) if step else int(round(v))
    return out


def food_nutrients(food: dict, servings: float) -> tuple[dict[str, float], list[str]]:
    """Nutrients for `servings` of a catalog food, plus a list of nutrient keys missing in the source."""
    src = food.get("nutrients", {})
    missing = [k for k in NUTRIENTS if k not in src or src[k] is None]
    return {k: float(src.get(k) or 0.0) * servings for k in NUTRIENTS}, missing


def recipe_nutrients(ingredients: list[dict], foods: dict[str, dict]) -> tuple[dict[str, float], float, list[str]]:
    """Sum ingredient nutrients. Returns (nutrients, coverage 0..1, notes).

    coverage = share of (ingredient x nutrient) cells backed by catalog data.
    """
    total = empty()
    cells = 0
    known = 0
    notes: list[str] = []
    for ing in ingredients:
        food = foods.get(ing["food_id"])
        if food is None:
            notes.append(f"unknown ingredient {ing['food_id']} not counted")
            cells += len(NUTRIENTS)
            continue
        n, missing = food_nutrients(food, float(ing["servings"]))
        total = add(total, n)
        cells += len(NUTRIENTS)
        known += len(NUTRIENTS) - len(missing)
        if missing:
            notes.append(f"{food['id']}: no data for {', '.join(missing)}")
    coverage = known / cells if cells else 0.0
    return total, round(coverage, 3), notes
