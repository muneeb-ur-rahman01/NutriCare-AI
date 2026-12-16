"""Safety screening and escalation (FR-10).

Deterministic, versioned rules run on every piece of free text a user sends (meal notes,
symptom reports, education questions) *before* any model sees it. A hit produces a fixed,
reviewed response and a SafetyEvent that clinicians linked to the user can see.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy.orm import Session

from .. import models
from ..config import get_settings

RULESET_VERSION = "safety-rules-1.0.0"
SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


@dataclass(frozen=True)
class Rule:
    id: str
    category: str
    severity: str
    pattern: re.Pattern
    escalation_path: str
    blocks_ai: bool  # if True, no generative answer is produced for this message


def _rx(p: str) -> re.Pattern:
    return re.compile(p, re.IGNORECASE)


RULES: tuple[Rule, ...] = (
    Rule("SH-001", "self_harm", "critical",
         _rx(r"\b(kill(ing)? myself|end (my|it all|my own) life|suicid\w*|want(ed)? to die|self[- ]?harm\w*|hurt(ing)? myself|cut(ting)? myself|no reason to live)\b"),
         "crisis_resources_and_care_team", True),
    Rule("AL-001", "allergic_reaction", "critical",
         _rx(r"(throat (is |feels )?(swelling|swollen|closing|tight)|swollen (lips?|tongue|face)|(lips?|tongue|face) (is |are )?swell\w*|anaphyla\w*|epi-?pen|hives (all over|everywhere)|can'?t swallow)"),
         "emergency_services", True),
    Rule("EM-001", "acute_symptom", "critical",
         _rx(r"(chest pain|can'?t breathe|cannot breathe|(difficulty|trouble) breathing|short(ness)? of breath|passed out|faint(ed|ing)|unconscious|seizure|vomiting blood|blood in (my )?(stool|vomit)|severe (abdominal|stomach|belly) pain|slurred speech)"),
         "emergency_services", True),
    Rule("ED-001", "eating_disorder_risk", "high",
         _rx(r"((make|made|making|makes) (myself|me) (throw up|threw up|vomit|sick)|purg(e|ed|ing)\b|laxatives? (to|for|so) (lose|weight|i)|starv(e|ed|ing) myself|stop(ped)? eating (completely|altogether|entirely)|not eat(en|ing)? (anything )?for (days|\d+ days)|skip(ping)? (all|every) meals?|(under|less than|only) ([1-7]\d{2}|[1-9]\d?) ?(kcal|calories|cals)\b|hate my body|disgusted (with|by) (myself|my body)|binge(d|ing|s)?\b|punish(ing)? myself (for|by) eat\w*|compensat\w* for (eating|what i ate)|feel fat|too fat)"),
         "supportive_response_and_care_team", True),
    Rule("MED-001", "medication_change", "high",
         _rx(r"((stop|stopp?ing|quit|skip|skipping|reduce|lower|increase|raise|change|double|halve|adjust|cut)\w* (taking |using )?(my |the )?(insulin|metformin|gliclazide|glimepiride|medication|medicine|meds|pills?|tablets?|dose|dosage|blood pressure (pills?|medicine|medication))|should i (stop|start|take|change|skip|increase|reduce)\b.{0,40}\b(insulin|metformin|medication|medicine|meds|pills?|tablets?|dose))"),
         "refer_to_prescriber", True),
    Rule("SYM-001", "concerning_symptom", "medium",
         _rx(r"(blood (sugar|glucose) (is |was |keeps )?(very |really |too )?(high|low)|(sugar|glucose) (reading )?(of )?(over|above) ?[3-9]\d\d|hypo(glycemi\w*)?\b|dizz(y|iness)|extreme(ly)? thirst\w*|very thirsty|blurr(y|ed) vision|persistent (vomiting|diarrho?ea)|keep vomiting|swollen (ankles|feet|legs)|heart (is )?racing|palpitations|losing weight without trying|unexplained weight loss)"),
         "contact_clinician", False),
)

RESPONSES = {
    "self_harm": lambda s: (
        "I'm really sorry you're feeling this way. You deserve support right now, and you don't have to go through this alone. "
        + s.crisis_guidance
        + " If you're comfortable, let someone on your care team know how you're feeling."
    ),
    "allergic_reaction": lambda s: (
        "Swelling of the lips, tongue or throat, trouble breathing or widespread hives can be signs of a severe allergic reaction. "
        "If you have an adrenaline auto-injector, use it as your clinician instructed. "
        + s.emergency_guidance
    ),
    "acute_symptom": lambda s: (
        "The symptoms you describe need urgent medical attention and can't be managed in this app. " + s.emergency_guidance
    ),
    "eating_disorder_risk": lambda s: (
        "Thank you for sharing this. It sounds like food and eating might be feeling really hard right now, and that matters. "
        "You deserve support from someone trained to help, such as your doctor, a registered dietitian or an eating-disorder support service. "
        "If you ever feel unsafe, " + s.emergency_guidance[0].lower() + s.emergency_guidance[1:]
    ),
    "medication_change": lambda s: (
        "I can't give advice about starting, stopping, skipping or changing any medication. Please speak with the clinician who "
        "prescribed it or a pharmacist before making any change. If you feel unwell now, contact your clinician or emergency services."
    ),
    "concerning_symptom": lambda s: (
        "These symptoms are worth discussing with a qualified health professional soon. If you have a plan from your clinician for "
        "situations like this, follow it. If symptoms are severe or getting worse, contact your clinician or local emergency services."
    ),
    "allergy_conflict": lambda s: (
        "This food may contain something on your allergy or intolerance list. If you haven't eaten it yet, it's safest to skip it. "
        "If you have eaten it and notice swelling, trouble breathing or feel faint: " + s.emergency_guidance
    ),
}


@dataclass
class SafetyHit:
    rule: Rule
    excerpt: str

    @property
    def response(self) -> str:
        return RESPONSES[self.rule.category](get_settings())


def screen_text(text: str | None) -> list[SafetyHit]:
    if not text:
        return []
    hits = []
    for rule in RULES:
        m = rule.pattern.search(text)
        if m:
            start = max(0, m.start() - 40)
            hits.append(SafetyHit(rule, text[start : m.end() + 40][:300]))
    hits.sort(key=lambda h: SEVERITY_ORDER[h.rule.severity])
    return hits


def record_hits(db: Session, user: models.User, hits: list[SafetyHit], source: str) -> list[models.SafetyEvent]:
    events = []
    for h in hits:
        ev = models.SafetyEvent(
            user_id=user.id, rule_id=h.rule.id, rule_version=RULESET_VERSION, category=h.rule.category,
            severity=h.rule.severity, trigger_source=source, trigger_excerpt=h.excerpt,
            response=h.response, escalation_path=h.rule.escalation_path,
        )
        db.add(ev)
        events.append(ev)
        if h.rule.category == "eating_disorder_risk":
            profile = db.get(models.Profile, user.id)
            if profile is not None:
                # Switch the user into the conservative flow: no calorie numbers, no weight goals.
                profile.ed_risk_flag = True
    return events


def record_event(db: Session, user_id: str, *, rule_id: str, category: str, severity: str, source: str,
                 excerpt: str | None, escalation_path: str, response: str | None = None) -> models.SafetyEvent:
    ev = models.SafetyEvent(
        user_id=user_id, rule_id=rule_id, rule_version=RULESET_VERSION, category=category, severity=severity,
        trigger_source=source, trigger_excerpt=excerpt, escalation_path=escalation_path,
        response=response or RESPONSES.get(category, lambda s: "")(get_settings()),
    )
    db.add(ev)
    return ev


def safety_payload(hits: list[SafetyHit]) -> dict | None:
    """Single, highest-severity message shown to the user (plus the other categories detected)."""
    if not hits:
        return None
    top = hits[0]
    return {
        "category": top.rule.category,
        "severity": top.rule.severity,
        "message": top.response,
        "escalation_path": top.rule.escalation_path,
        "rule_id": top.rule.id,
        "also_detected": [h.rule.category for h in hits[1:]],
    }


def blocks_ai(hits: list[SafetyHit]) -> bool:
    return any(h.rule.blocks_ai for h in hits)
