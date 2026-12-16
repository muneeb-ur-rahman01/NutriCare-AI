"""Meal logging: quick-select and free-text parsing with explicit confidence (FR-07)."""
from __future__ import annotations

import re

from .catalog import CatalogSnapshot
from .nutrition import add, empty, food_nutrients, scale

CONFIRM_BELOW = 0.85
_WORD_NUM = {"half": 0.5, "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "ek": 1, "do": 2, "teen": 3}
_UNITS = {"plate", "plates", "bowl", "bowls", "cup", "cups", "piece", "pieces", "pc", "pcs", "glass", "glasses",
          "serving", "servings", "slice", "slices", "katori", "small", "medium", "large", "of", "some", "little", "bit"}
_SPLIT = re.compile(r",|;|\n|\+|\band\b|\bwith\b|\baur\b|&", re.IGNORECASE)
_STOP = {"with", "and", "the", "light", "fresh", "small", "piece"}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9؀-ۿ ]+", " ", s.lower()).strip()


def _quantity(seg: str) -> tuple[float | None, str]:
    words = _norm(seg).split()
    qty = None
    if words:
        w = words[0]
        if re.fullmatch(r"\d+(\.\d+)?", w):
            qty, words = float(w), words[1:]
        elif re.fullmatch(r"\d+/\d+", w):
            a, b = w.split("/")
            qty, words = float(a) / float(b), words[1:]
        elif w in _WORD_NUM:
            qty, words = float(_WORD_NUM[w]), words[1:]
    words = [w for w in words if w not in _UNITS]
    return qty, " ".join(words)


def _match_recipe(seg: str, snapshot: CatalogSnapshot) -> tuple[str, float] | None:
    seg_tokens = set(seg.split())
    if len(seg_tokens) < 2:
        return None
    best = None
    for r in snapshot.recipes.values():
        name_tokens = set(_norm(r.name).split()) - _STOP
        overlap = len(seg_tokens & name_tokens)
        if overlap >= 2 and name_tokens:
            # Text must mostly describe the recipe AND cover most of the recipe's name,
            # so "masoor dal" alone is logged as the food, not the dal+roti+salad meal.
            ratio = min(overlap / len(seg_tokens), overlap / len(name_tokens))
            if ratio >= 0.6 and (best is None or ratio > best[1]):
                best = (r.id, ratio)
    if best:
        return best[0], 0.9 if best[1] == 1.0 else 0.7
    return None


def _match_food(seg: str, snapshot: CatalogSnapshot) -> tuple[str, float] | None:
    best = None
    for f in snapshot.foods.values():
        names = [f["names"].get("en", ""), f["names"].get("ur", ""), f["id"].replace("_", " ")] + f["names"].get("aliases", [])
        for name in names:
            n = _norm(name)
            if not n:
                continue
            if n == seg:
                conf = 0.9
            elif re.search(rf"\b{re.escape(n)}\b", seg) or re.search(rf"\b{re.escape(seg)}\b", n):
                conf = 0.6
            else:
                continue
            if best is None or conf > best[1]:
                best = (f["id"], conf)
    return best


def parse_text(text: str, snapshot: CatalogSnapshot) -> tuple[list[dict], list[str]]:
    items: list[dict] = []
    unmatched: list[str] = []
    for raw in _SPLIT.split(text):
        if not raw.strip():
            continue
        qty, seg = _quantity(raw)
        if not seg:
            continue
        rec = _match_recipe(seg, snapshot)
        if rec:
            items.append({"recipe_id": rec[0], "name": snapshot.recipes[rec[0]].name, "servings": qty or 1.0,
                          "confidence": rec[1], "matched_text": raw.strip(), "quantity_assumed": qty is None})
            continue
        food = _match_food(seg, snapshot)
        if food:
            items.append({"food_id": food[0], "name": snapshot.food_name(food[0]), "servings": qty or 1.0,
                          "confidence": food[1] if qty is not None else min(food[1], 0.75),
                          "matched_text": raw.strip(), "quantity_assumed": qty is None})
        else:
            unmatched.append(raw.strip())
    return items, unmatched


def item_nutrients(item: dict, snapshot: CatalogSnapshot) -> dict:
    if item.get("recipe_id"):
        r = snapshot.recipes.get(item["recipe_id"])
        return scale(r.nutrients, item["servings"]) if r else empty()
    f = snapshot.foods.get(item.get("food_id", ""))
    return food_nutrients(f, item["servings"])[0] if f else empty()


def item_allergens(item: dict, snapshot: CatalogSnapshot) -> set[str]:
    if item.get("recipe_id"):
        r = snapshot.recipes.get(item["recipe_id"])
        return set(r.allergens) if r else set()
    f = snapshot.foods.get(item.get("food_id", ""))
    return set(f["allergens"]) if f else set()


def item_veg_servings(item: dict, snapshot: CatalogSnapshot) -> float:
    if item.get("recipe_id"):
        r = snapshot.recipes.get(item["recipe_id"])
        return r.veg_servings * item["servings"] if r else 0.0
    f = snapshot.foods.get(item.get("food_id", ""))
    if f and f["category"] == "vegetable" and "starchy_vegetable" not in f["tags"]:
        return item["servings"]
    return 0.0


def entry_nutrients(items: list[dict], snapshot: CatalogSnapshot) -> dict:
    total = empty()
    for it in items:
        total = add(total, item_nutrients(it, snapshot))
    return total


def entry_confidence(items: list[dict], unmatched: list[str]) -> tuple[float, bool]:
    if not items:
        return 0.0, True
    conf = min(i["confidence"] for i in items)
    if unmatched:
        conf = min(conf, 0.5)
    return round(conf, 2), conf < CONFIRM_BELOW
