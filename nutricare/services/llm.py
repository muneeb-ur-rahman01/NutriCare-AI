"""LLM layer: explains and arranges, never decides (PRD §6/§7).

The model receives only the already-validated plan. Its output passes an output guard; if the
guard finds a problem (a nutrient number, a medication instruction, an excluded food), the
deterministic template text is used instead. Prompts are versioned files in nutricare/prompts.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

import httpx

from ..config import get_settings

log = logging.getLogger("nutricare.llm")
PROMPT_DIR = Path(__file__).resolve().parent.parent / "prompts"

_NUMBER_WITH_UNIT = re.compile(r"\d+(\.\d+)?\s*(k?cal(orie)?s?|kcal|g\b|grams?|mg\b|milligrams?|%)", re.IGNORECASE)
_MEDICATION = re.compile(r"\b(insulin|metformin|medication|medicine|dose|dosage|pills?|tablets?)\b", re.IGNORECASE)
_CLAIMS = re.compile(r"\b(cure[sd]?|revers(e|es|ing)|treats?|heal(s|ing)?|guarantee[sd]?|diagnos\w*)\b", re.IGNORECASE)
_WEIGHT_LOSS = re.compile(r"\b(lose weight|weight loss|burn fat|calorie deficit|slim down)\b", re.IGNORECASE)


def load_prompt(name: str) -> tuple[str, str]:
    path = PROMPT_DIR / f"{name}.txt"
    return path.read_text(encoding="utf-8"), path.stem


def guard_text(text: str, *, forbidden_terms: set[str], allow_numbers: bool = False, hide_weight_talk: bool = False) -> list[str]:
    issues = []
    if not text or len(text) > 4000:
        issues.append("empty_or_too_long")
        return issues
    if not allow_numbers and _NUMBER_WITH_UNIT.search(text):
        issues.append("nutrient_number_from_model")
    if _MEDICATION.search(text):
        issues.append("medication_reference")
    if _CLAIMS.search(text):
        issues.append("medical_claim")
    if hide_weight_talk and _WEIGHT_LOSS.search(text):
        issues.append("weight_loss_language")
    low = text.lower()
    for term in forbidden_terms:
        if term and re.search(rf"\b{re.escape(term.lower())}\b", low):
            issues.append(f"mentions_excluded:{term}")
    return issues


class LLMClient:
    def __init__(self) -> None:
        self.s = get_settings()

    @property
    def enabled(self) -> bool:
        return self.s.llm_provider == "openai_compatible"

    @property
    def model_id(self) -> str:
        return self.s.llm_model if self.enabled else "template"

    def complete(self, system: str, user: str, max_tokens: int = 400) -> str | None:
        """Call an OpenAI-compatible endpoint (vLLM / Triton OpenAI frontend). None on any failure."""
        if not self.enabled:
            return None
        try:
            r = httpx.post(
                f"{self.s.llm_base_url.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {self.s.llm_api_key}"},
                json={
                    "model": self.s.llm_model,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                    "temperature": 0.2,
                    "max_tokens": max_tokens,
                },
                timeout=self.s.llm_timeout_s,
            )
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"].strip()
        except Exception as exc:  # network, schema, timeout: always fall back to templates
            log.warning("LLM call failed, using template: %s", exc)
            return None


def _template_rationale(plan: dict) -> str:
    first = plan["days"][0]
    names = [m["name"] for m in first["meals"]]
    hc = plan["hard_constraints"]
    respected = []
    if hc["excluded_allergens"]:
        respected.append("avoids " + ", ".join(sorted(hc["excluded_allergens"])))
    if hc["excluded_tags"]:
        respected.append("leaves out " + ", ".join(sorted(t.replace("_", " ") for t in hc["excluded_tags"])))
    if hc["per_day_max"] or hc["per_meal_max"]:
        respected.append("stays within the nutrition limits on your care plan")
    reasons = sorted({w for d in plan["days"] for m in d["meals"] for w in m["why"]})
    parts = [
        f"This {len(plan['days'])}-day plan is built from approved home-style recipes. "
        f"Day one starts with {names[0]}" + (f", then {', '.join(names[1:])}." if len(names) > 1 else "."),
    ]
    if respected:
        parts.append("Every meal " + "; ".join(respected) + ".")
    if reasons:
        parts.append("Why these meals: " + "; ".join(reasons[:4]) + ".")
    parts.append("Swap any meal you don't fancy; alternatives listed with each meal also fit your constraints.")
    return " ".join(parts)


def explain_plan(plan: dict, *, forbidden_terms: set[str], hide_weight_talk: bool) -> tuple[str, str]:
    """Returns (text, source) where source records the model/prompt version or 'template'."""
    fallback = _template_rationale(plan)
    client = LLMClient()
    if not client.enabled:
        return fallback, "template:plan_rationale_v1"
    system, prompt_id = load_prompt("plan_explainer_v1")
    compact = {
        "days": [{"date": d["date"], "meals": [{"slot": m["slot"], "name": m["name"], "why": m["why"]} for m in d["meals"]]} for d in plan["days"]],
        "respected_constraints": {k: sorted(v) if isinstance(v, dict) else v for k, v in plan["hard_constraints"].items()},
        "notices": [n["message"] for n in plan["notices"]],
    }
    text = client.complete(system, json.dumps(compact, ensure_ascii=False))
    if text is None:
        return fallback, "template:plan_rationale_v1 (llm_unavailable)"
    issues = guard_text(text, forbidden_terms=forbidden_terms, hide_weight_talk=hide_weight_talk)
    if issues:
        log.info("LLM rationale rejected by guard: %s", issues)
        return fallback, f"template:plan_rationale_v1 (guard_rejected:{','.join(issues)})"
    return text, f"{client.model_id}:{prompt_id}"
