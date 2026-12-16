"""Pydantic request schemas (FR-01, FR-02). Responses are plain dicts built by services."""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from .services.constraints import CONSTRAINT_KINDS, DIET_PATTERNS, RELIGIOUS_PREFERENCES
from .services.nutrition import NUTRIENTS

MealSlot = Literal["breakfast", "lunch", "dinner", "snack"]
GOALS = {"more_vegetables", "more_fiber", "more_protein", "reduce_sodium", "reduce_added_sugar",
         "manage_blood_sugar", "weight_management", "budget_friendly", "regular_meals", "hydration"}
EQUIPMENT = {"stove", "oven", "microwave", "pressure_cooker", "blender"}


_EMAIL = r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$"


class RegisterIn(BaseModel):
    display_name: str = Field(min_length=1, max_length=120)
    email: str = Field(max_length=254, pattern=_EMAIL)
    password: str = Field(min_length=8, max_length=128)
    consents: list[str] = []
    tenant_id: str | None = None

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("password")
    @classmethod
    def _strength(cls, v: str) -> str:
        if v.isdigit() or v.isalpha():
            raise ValueError("password must mix letters with numbers or symbols")
        return v

    @field_validator("display_name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name is required")
        return v


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


def _check_strength(v: str) -> str:
    if len(v) < 8 or v.isdigit() or v.isalpha():
        raise ValueError("password must be at least 8 characters and mix letters with numbers or symbols")
    return v


class ChangePasswordIn(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def _strength(cls, v: str) -> str:
        return _check_strength(v)


class StaffCreateIn(BaseModel):
    display_name: str = Field(min_length=1, max_length=120)
    email: str = Field(max_length=254, pattern=_EMAIL)
    role: Literal["clinician", "caregiver", "curator", "admin"]
    password: str | None = Field(default=None, min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("password")
    @classmethod
    def _strength(cls, v: str | None) -> str | None:
        return _check_strength(v) if v else v


class UserUpdateIn(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    role: Literal["clinician", "caregiver", "curator", "admin"] | None = None
    is_active: bool | None = None


class ConsentIn(BaseModel):
    granted: bool


class ProfileIn(BaseModel):
    locale: str = "en-PK"
    age_band: Literal["under_18", "18_39", "40_64", "65_plus"] | None = None
    diet_pattern: str = "omnivore"
    religious_preferences: list[str] = []
    liked_cuisines: list[str] = []
    disliked_foods: list[str] = []
    excluded_ingredients: list[str] = []
    budget_per_day: float | None = Field(default=None, gt=0)
    cooking_equipment: list[str] = ["stove"]
    max_prep_minutes: int | None = Field(default=None, ge=5, le=240)
    meal_slots: list[MealSlot] = ["breakfast", "lunch", "dinner", "snack"]
    goals: list[str] = []
    daily_kcal_goal: int | None = None
    hide_calorie_numbers: bool = False
    retention_days: int = Field(default=730, ge=30, le=3650)

    @field_validator("diet_pattern")
    @classmethod
    def _diet(cls, v: str) -> str:
        if v not in DIET_PATTERNS:
            raise ValueError(f"diet_pattern must be one of {sorted(DIET_PATTERNS)}")
        return v

    @field_validator("religious_preferences")
    @classmethod
    def _rel(cls, v: list[str]) -> list[str]:
        bad = set(v) - RELIGIOUS_PREFERENCES.keys()
        if bad:
            raise ValueError(f"unknown preferences {sorted(bad)}; allowed {sorted(RELIGIOUS_PREFERENCES)}")
        return v

    @field_validator("goals")
    @classmethod
    def _goals(cls, v: list[str]) -> list[str]:
        bad = set(v) - GOALS
        if bad:
            raise ValueError(f"unknown goals {sorted(bad)}; allowed {sorted(GOALS)}")
        return v

    @field_validator("cooking_equipment")
    @classmethod
    def _equip(cls, v: list[str]) -> list[str]:
        bad = set(v) - EQUIPMENT
        if bad:
            raise ValueError(f"unknown equipment {sorted(bad)}; allowed {sorted(EQUIPMENT)}")
        return v

    @field_validator("meal_slots")
    @classmethod
    def _slots(cls, v: list[str]) -> list[str]:
        if not v or len(set(v)) != len(v):
            raise ValueError("meal_slots must be non-empty and unique")
        return v


class AllergyIn(BaseModel):
    allergen: str = Field(min_length=1, max_length=60)
    kind: Literal["allergy", "intolerance"] = "allergy"
    severity: Literal["mild", "moderate", "severe", "anaphylaxis"] = "moderate"


class ConditionIn(BaseModel):
    code: str = Field(min_length=2, max_length=60, pattern=r"^[a-z0-9_]+$")
    notes: str | None = Field(default=None, max_length=500)


class ConstraintIn(BaseModel):
    kind: str
    params: dict
    pathway: str | None = None
    rationale: str | None = Field(default=None, max_length=1000)
    effective_from: date | None = None
    effective_to: date | None = None

    @model_validator(mode="after")
    def _check(self) -> "ConstraintIn":
        k, p = self.kind, self.params
        if k not in CONSTRAINT_KINDS:
            raise ValueError(f"kind must be one of {sorted(CONSTRAINT_KINDS)}")
        need = {
            "exclude_food": {"food_id"}, "exclude_tag": {"tag"}, "exclude_allergen": {"allergen"},
            "max_per_meal": {"nutrient", "value"}, "max_per_day": {"nutrient", "value"},
            "min_per_day": {"nutrient", "value"}, "kcal_range_per_day": {"min", "max"},
        }[k]
        if not need <= p.keys():
            raise ValueError(f"{k} needs params {sorted(need)}")
        if "nutrient" in p and p["nutrient"] not in NUTRIENTS:
            raise ValueError(f"nutrient must be one of {NUTRIENTS}")
        if "value" in p and (not isinstance(p["value"], (int, float)) or p["value"] <= 0):
            raise ValueError("value must be a positive number")
        if k == "kcal_range_per_day" and not (800 <= p["min"] < p["max"] <= 5000):
            raise ValueError("kcal range must satisfy 800 <= min < max <= 5000")
        if self.effective_from and self.effective_to and self.effective_to < self.effective_from:
            raise ValueError("effective_to is before effective_from")
        return self


class CarePlanImportIn(BaseModel):
    clinician_name: str = Field(max_length=120)
    document_date: date
    constraints: list[ConstraintIn] = Field(min_length=1, max_length=50)
    confirm: bool = False


class ConstraintReviewIn(BaseModel):
    decision: Literal["approve", "reject", "retire"]
    note: str | None = Field(default=None, max_length=1000)


class ConstraintModifyIn(BaseModel):
    params: dict
    rationale: str | None = None


class PlanGenerateIn(BaseModel):
    start_date: date | None = None
    days: int = Field(default=7, ge=1, le=14)


class SwapIn(BaseModel):
    date: date
    slot: MealSlot
    recipe_id: str


class FeedbackIn(BaseModel):
    recipe_id: str
    rating: Literal[-1, 1]
    reason: str | None = Field(default=None, max_length=300)


class LogItemIn(BaseModel):
    food_id: str | None = None
    recipe_id: str | None = None
    servings: float = Field(default=1.0, gt=0, le=20)

    @model_validator(mode="after")
    def _one(self) -> "LogItemIn":
        if bool(self.food_id) == bool(self.recipe_id):
            raise ValueError("give exactly one of food_id or recipe_id")
        return self


class MealLogIn(BaseModel):
    logged_for: date | None = None
    meal_slot: MealSlot | None = None
    text: str | None = Field(default=None, max_length=1000)
    items: list[LogItemIn] = []
    notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _some(self) -> "MealLogIn":
        if not self.text and not self.items:
            raise ValueError("provide text or items")
        return self


class LogCorrectionIn(BaseModel):
    items: list[LogItemIn] = Field(min_length=1)
    meal_slot: MealSlot | None = None


class HabitLogIn(BaseModel):
    logged_for: date | None = None
    habit_type: Literal["water_glasses", "vegetable_servings", "mindful_meal", "activity_minutes", "custom"]
    value: float = Field(ge=0, le=1000)
    notes: str | None = Field(default=None, max_length=500)


class ReminderIn(BaseModel):
    kind: Literal["hydration", "meal_log", "meal_prep", "custom"]
    time_of_day: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    weekdays: list[int] = [0, 1, 2, 3, 4, 5, 6]
    message: str = Field(default="", max_length=200)
    enabled: bool = True


class CareLinkIn(BaseModel):
    member_id: str
    role: Literal["clinician", "caregiver"]


class ExportIn(BaseModel):
    days: int = Field(default=30, ge=1, le=365)
    share_with: list[str] = []


class QuestionIn(BaseModel):
    question: str = Field(min_length=3, max_length=1000)


class SymptomIn(BaseModel):
    text: str = Field(min_length=3, max_length=2000)


class ResolveIn(BaseModel):
    note: str = Field(min_length=1, max_length=1000)


class StaffIn(BaseModel):
    display_name: str
    role: Literal["clinician", "caregiver", "curator", "admin"]


class FoodIn(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9_]{2,60}$")
    names: dict
    category: str
    serving_desc: str
    serving_g: float = Field(gt=0)
    nutrients: dict[str, float]
    allergens: list[str] = []
    tags: list[str] = []
    cost_per_serving: float | None = Field(default=None, ge=0)
    source: str = Field(min_length=3)
    source_ref: str | None = None

    @model_validator(mode="after")
    def _check(self) -> "FoodIn":
        from .services.nutrition import ALLERGEN_VOCAB
        if "en" not in self.names:
            raise ValueError("names.en is required")
        missing = set(NUTRIENTS) - self.nutrients.keys()
        if missing:
            raise ValueError(f"missing nutrients {sorted(missing)}")
        if any(v < 0 for v in self.nutrients.values()):
            raise ValueError("nutrient values must be >= 0")
        for a in self.allergens:
            base = a.removesuffix("_may_contain")
            if base not in ALLERGEN_VOCAB:
                raise ValueError(f"unknown allergen tag {a}")
        return self


class RecipeIn(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9_]{2,60}$")
    name: str
    meal_types: list[MealSlot] = Field(min_length=1)
    ingredients: list[LogItemIn] = Field(min_length=1)
    steps: list[str] = []
    cultural_tags: list[str] = []
    equipment: list[str] = []
    prep_minutes: int = Field(default=30, ge=1, le=600)
    source: str = "in-house"
