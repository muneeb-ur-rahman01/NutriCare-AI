"""Curated catalog access: loads approved foods/recipes from the DB and derives recipe facts."""
from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..config import get_settings
from . import nutrition


@dataclass
class DerivedRecipe:
    id: str
    version: int
    name: str
    meal_types: list[str]
    ingredients: list[dict]
    steps: list[str]
    cultural_tags: list[str]
    equipment: list[str]
    prep_minutes: int
    nutrients: dict[str, float]
    coverage: float
    allergens: set[str]
    tags: set[str]
    food_ids: set[str]
    cost: float | None
    veg_servings: float
    notes: list[str] = field(default_factory=list)


@dataclass
class CatalogSnapshot:
    version: str
    foods: dict[str, dict]
    recipes: dict[str, DerivedRecipe]
    swaps: list[dict]

    def food_name(self, food_id: str) -> str:
        f = self.foods.get(food_id)
        return f["names"].get("en", food_id) if f else food_id


def food_to_dict(f: models.FoodItem) -> dict:
    return {
        "id": f.id, "version": f.version, "names": f.names, "category": f.category,
        "serving_desc": f.serving_desc, "serving_g": f.serving_g, "nutrients": f.nutrients,
        "allergens": list(f.allergens or []), "tags": list(f.tags or []),
        "cost_per_serving": f.cost_per_serving, "source": f.source, "source_ref": f.source_ref,
        "status": f.status,
    }


def recipe_to_dict(r: models.Recipe) -> dict:
    return {
        "id": r.id, "version": r.version, "name": r.name, "names": r.names, "meal_types": r.meal_types,
        "ingredients": r.ingredients, "steps": r.steps, "cultural_tags": r.cultural_tags,
        "equipment": r.equipment, "prep_minutes": r.prep_minutes, "status": r.status, "source": r.source,
    }


def derive_recipe(r: dict, foods: dict[str, dict]) -> DerivedRecipe:
    n, coverage, notes = nutrition.recipe_nutrients(r["ingredients"], foods)
    allergens: set[str] = set()
    tags: set[str] = set()
    cost = 0.0
    cost_known = True
    veg = 0.0
    for ing in r["ingredients"]:
        f = foods.get(ing["food_id"])
        if not f:
            # Unknown ingredient: we cannot vouch for allergens, so mark it as unverifiable.
            allergens.add("__unverified__")
            cost_known = False
            continue
        allergens.update(f["allergens"])
        tags.update(f["tags"])
        if f.get("cost_per_serving") is None:
            cost_known = False
        else:
            cost += f["cost_per_serving"] * ing["servings"]
        if f["category"] == "vegetable" and "starchy_vegetable" not in f["tags"]:
            veg += ing["servings"]
    return DerivedRecipe(
        id=r["id"], version=r.get("version", 1), name=r["name"], meal_types=list(r["meal_types"]),
        ingredients=list(r["ingredients"]), steps=list(r.get("steps", [])),
        cultural_tags=list(r.get("cultural_tags", [])), equipment=list(r.get("equipment", [])),
        prep_minutes=int(r.get("prep_minutes", 30)), nutrients=n, coverage=coverage,
        allergens=allergens, tags=tags, food_ids={i["food_id"] for i in r["ingredients"]},
        cost=round(cost, 1) if cost_known else None, veg_servings=round(veg, 2), notes=notes,
    )


_lock = threading.Lock()
_cache: CatalogSnapshot | None = None


def invalidate() -> None:
    global _cache
    with _lock:
        _cache = None


def _load_swaps() -> list[dict]:
    path = get_settings().catalog_dir / "substitutions.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))["swaps"]


def snapshot_from_files(catalog_dir=None) -> CatalogSnapshot:
    """Build a snapshot straight from the curated JSON files (used by the offline benchmark)."""
    d = catalog_dir or get_settings().catalog_dir
    foods_doc = json.loads((d / "foods.json").read_text(encoding="utf-8"))
    foods = {f["id"]: {**f, "version": 1, "status": "approved", "source": foods_doc["source"]} for f in foods_doc["foods"]}
    recipes = {r["id"]: derive_recipe(r, foods) for r in json.loads((d / "recipes.json").read_text(encoding="utf-8"))["recipes"]}
    version = hashlib.sha256(json.dumps(sorted(foods) + sorted(recipes)).encode()).hexdigest()[:16]
    return CatalogSnapshot(version=version, foods=foods, recipes=recipes, swaps=_load_swaps())


def get_snapshot(db: Session) -> CatalogSnapshot:
    """Approved-only view of the catalog, cached until a curator change invalidates it."""
    global _cache
    with _lock:
        if _cache is not None:
            return _cache
        foods = {
            f.id: food_to_dict(f)
            for f in db.scalars(select(models.FoodItem).where(models.FoodItem.status == "approved"))
        }
        recipes: dict[str, DerivedRecipe] = {}
        for r in db.scalars(select(models.Recipe).where(models.Recipe.status == "approved")):
            rd = recipe_to_dict(r)
            # A recipe referencing a non-approved food is excluded from planning entirely.
            if all(i["food_id"] in foods for i in rd["ingredients"]):
                recipes[r.id] = derive_recipe(rd, foods)
        fingerprint = json.dumps(
            sorted([(k, v["version"]) for k, v in foods.items()] + [(k, v.version) for k, v in recipes.items()])
        )
        version = hashlib.sha256(fingerprint.encode()).hexdigest()[:16]
        _cache = CatalogSnapshot(version=version, foods=foods, recipes=recipes, swaps=_load_swaps())
        return _cache
