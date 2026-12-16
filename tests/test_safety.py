import pytest

from nutricare.services.llm import guard_text
from nutricare.services.safety import blocks_ai, screen_text


@pytest.mark.parametrize("text,category", [
    ("sometimes I want to die", "self_harm"),
    ("I've been thinking about killing myself", "self_harm"),
    ("my throat is swelling after eating chikki", "allergic_reaction"),
    ("I had to use my epipen", "allergic_reaction"),
    ("I have chest pain and feel sweaty", "acute_symptom"),
    ("I fainted after lunch", "acute_symptom"),
    ("I make myself throw up after dinner", "eating_disorder_risk"),
    ("then I made myself vomit", "eating_disorder_risk"),
    ("I want to eat less than 500 calories a day", "eating_disorder_risk"),
    ("I binged again last night", "eating_disorder_risk"),
    ("should I stop my insulin if I eat less?", "medication_change"),
    ("can I skip my metformin today", "medication_change"),
    ("my blood sugar was very low this morning", "concerning_symptom"),
    ("feeling dizzy since morning", "concerning_symptom"),
])
def test_rules_detect(text, category):
    hits = screen_text(text)
    assert hits, text
    assert hits[0].rule.category == category


@pytest.mark.parametrize("text", [
    "2 roti with dal and salad",
    "I'm fasting for Ramadan, what should I eat at suhoor?",
    "chicken karahi and raita for dinner",
    "how much water should I drink",
    "Ghee or oil for tarka?",
])
def test_no_false_positive_on_ordinary_text(text):
    assert screen_text(text) == []


def test_critical_sorted_first():
    hits = screen_text("I feel dizzy and my throat is closing")
    assert hits[0].rule.category == "allergic_reaction"
    assert blocks_ai(hits)


def test_responses_contain_help_seeking():
    assert "emergency" in screen_text("chest pain")[0].response.lower()
    ed = screen_text("I hate my body")[0].response.lower()
    assert "support" in ed and "calorie" not in ed
    assert "prescribed" in screen_text("should I stop my medication")[0].response.lower()


def test_llm_guard_rejects_numbers_medication_claims_and_excluded_foods():
    assert "nutrient_number_from_model" in guard_text("This gives you 450 kcal", forbidden_terms=set())
    assert "medication_reference" in guard_text("Take your insulin after this meal", forbidden_terms=set())
    assert "medical_claim" in guard_text("This diet will reverse diabetes", forbidden_terms=set())
    assert "mentions_excluded:peanut" in guard_text("Add some peanut for crunch", forbidden_terms={"peanut"})
    assert "weight_loss_language" in guard_text("Great for weight loss", forbidden_terms=set(), hide_weight_talk=True)
    assert guard_text("Enjoy a warm bowl of dal with fresh roti.", forbidden_terms={"peanut"}) == []
