"""Shopping list aggregation (FR-06)."""
from __future__ import annotations

import math
from collections import defaultdict

from .catalog import CatalogSnapshot

CATEGORY_ORDER = ["vegetable", "fruit", "legume", "grain", "poultry", "meat", "fish", "seafood", "egg",
                  "dairy", "nut_seed", "fat_oil", "condiment", "sweetener"]


def build_shopping_list(plan: dict, snapshot: CatalogSnapshot, currency: str) -> dict:
    servings: dict[str, float] = defaultdict(float)
    for day in plan["days"]:
        for meal in day["meals"]:
            for ing in meal["ingredients"]:
                servings[ing["food_id"]] += ing["servings"]

    groups: dict[str, list[dict]] = defaultdict(list)
    total_cost = 0.0
    cost_complete = True
    for fid, s in servings.items():
        food = snapshot.foods[fid]
        grams = food["serving_g"] * s
        cost = food.get("cost_per_serving")
        item_cost = None
        if cost is None:
            cost_complete = False
        else:
            item_cost = round(cost * s)
            total_cost += cost * s
        groups[food["category"]].append({
            "food_id": fid,
            "name": food["names"].get("en", fid),
            "local_name": food["names"].get("ur"),
            "approx_quantity_g": int(math.ceil(grams / 10.0) * 10),
            "servings": round(s, 1),
            "serving_desc": food["serving_desc"],
            "cost_estimate": item_cost,
        })
    ordered = [
        {"category": c, "items": sorted(groups[c], key=lambda i: i["name"])}
        for c in CATEGORY_ORDER + sorted(set(groups) - set(CATEGORY_ORDER))
        if c in groups
    ]
    return {
        "days": len(plan["days"]),
        "groups": ordered,
        "total_cost_estimate": round(total_cost) if cost_complete else None,
        "currency": currency,
        "note": "Quantities are approximate cooked/ready weights rounded up; buy dry pulses and rice by "
                "roughly 40-45% of the cooked weight. Costs are rough local estimates.",
    }
