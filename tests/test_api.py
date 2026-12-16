from datetime import date

from tests.conftest import ALL_CONSENTS, auth

PROFILE = {"diet_pattern": "omnivore", "religious_preferences": ["halal"], "liked_cuisines": ["pakistani"],
           "goals": ["more_vegetables", "reduce_sodium"], "budget_per_day": 1000, "cooking_equipment": ["stove"]}


def test_requires_auth(client):
    assert client.get("/me").status_code == 401
    assert client.get("/me", headers=auth("nc_bad")).status_code == 401


def test_register_login_logout(client):
    body = {"display_name": "Sana", "email": "Sana@Example.com", "password": "pass-1234",
            "consents": ["terms_and_limits", "profile_processing"]}
    r = client.post("/auth/register", json=body)
    assert r.status_code == 201 and "token" not in r.json()                                  # register, then sign in
    assert client.post("/auth/register", json=body).status_code == 409                       # duplicate email
    assert client.post("/auth/register", json={**body, "email": "x@example.com", "password": "abcdefgh"}).status_code == 422  # weak
    assert client.post("/auth/register", json={**body, "email": "y@example.com", "consents": []}).status_code == 422   # consent
    assert client.post("/auth/login", json={"email": "sana@example.com", "password": "wrong-pass"}).status_code == 401
    r = client.post("/auth/login", json={"email": "sana@example.com", "password": "pass-1234"})
    assert r.status_code == 200
    h = auth(r.json()["token"])
    me = client.get("/me", headers=h).json()
    assert me["email"] == "sana@example.com" and me["consents"]["terms_and_limits"] and "self:manage" in me["permissions"]
    assert client.post("/auth/logout", headers=h).status_code == 204
    assert client.get("/me", headers=h).status_code == 401


def test_consent_gating(client, new_user):
    h, _ = new_user(consents=[])
    client.put("/me/consents/profile_processing", json={"granted": False}, headers=h)
    r = client.put("/me/profile", json=PROFILE, headers=h)
    assert r.status_code == 403 and r.json()["detail"]["error"] == "consent_required"
    assert client.put("/me/consents/profile_processing", json={"granted": True}, headers=h).status_code == 200
    assert client.put("/me/profile", json=PROFILE, headers=h).status_code == 200
    assert client.post("/me/allergies", json={"allergen": "egg"}, headers=h).status_code == 403  # no health consent


def test_extreme_calorie_goal_rejected(client, new_user):
    h, _ = new_user()
    r = client.put("/me/profile", json={**PROFILE, "daily_kcal_goal": 700}, headers=h)
    assert r.status_code == 422 and r.json()["detail"]["error"] == "calorie_goal_out_of_range"


def test_full_user_journey(client, new_user):
    h, uid = new_user(profile=PROFILE)
    assert client.post("/me/allergies", json={"allergen": "shellfish", "severity": "anaphylaxis"}, headers=h).status_code == 201
    r = client.post("/plans/generate", json={"days": 7, "start_date": date.today().isoformat()}, headers=h)
    assert r.status_code == 201, r.text
    plan = r.json()
    assert plan["validation"]["passed"]
    assert len(plan["plan"]["days"]) == 7
    assert "prawn_curry_rice" not in {m["recipe_id"] for d in plan["plan"]["days"] for m in d["meals"]}
    assert plan["plan"]["uncertainty_note"]
    assert plan["rationale"]

    sl = client.get(f"/plans/{plan['id']}/shopping-list", headers=h).json()
    assert sl["groups"] and sl["currency"] == "PKR"

    # swap: allowed alternative works, allergen recipe is refused
    day0 = plan["plan"]["days"][0]
    lunch = next(m for m in day0["meals"] if m["slot"] == "lunch")
    if lunch["substitutions"]:
        r = client.post(f"/plans/{plan['id']}/swap", json={"date": day0["date"], "slot": "lunch", "recipe_id": lunch["substitutions"][0]["recipe_id"]}, headers=h)
        assert r.status_code == 200, r.text
    r = client.post(f"/plans/{plan['id']}/swap", json={"date": day0["date"], "slot": "lunch", "recipe_id": "prawn_curry_rice"}, headers=h)
    assert r.status_code == 422

    # text log with uncertainty, then correction
    r = client.post("/logs/meal", json={"text": "2 roti, masoor dal and some salad", "meal_slot": "lunch"}, headers=h)
    assert r.status_code == 201, r.text
    log = r.json()
    assert {i.get("food_id") for i in log["items"]} >= {"wheat_chapati", "masoor_dal_cooked"}
    assert log["needs_confirmation"]
    r = client.patch(f"/logs/{log['id']}", json={"items": [{"recipe_id": "masoor_dal_roti", "servings": 1}]}, headers=h)
    assert r.status_code == 200 and r.json()["corrected"] and not r.json()["needs_confirmation"]

    # allergy conflict on logging
    r = client.post("/logs/meal", json={"items": [{"food_id": "shrimp_cooked", "servings": 1}], "meal_slot": "dinner"}, headers=h)
    assert r.json()["safety"]["category"] == "allergy_conflict"

    assert client.post("/logs/habit", json={"habit_type": "water_glasses", "value": 4}, headers=h).status_code == 201
    msgs = client.get("/feedback/today", headers=h).json()["messages"]
    assert msgs and not any(w in " ".join(msgs).lower() for w in ("bad", "cheat", "fail"))

    prog = client.get("/progress?days=7", headers=h).json()
    today = prog["days"][-1]
    assert today["meals_logged"] == 2 and today["adherence_estimate"] is not None
    assert prog["days"][0]["missing_data"] in (True, False)
    assert "estimate" in prog["disclaimer"]

    # reminders are user-controlled
    rid = client.post("/reminders", json={"kind": "hydration", "time_of_day": "10:00"}, headers=h).json()["id"]
    assert len(client.get("/reminders/due?at=10:00&weekday=2", headers=h).json()) == 1
    client.put(f"/reminders/{rid}", json={"kind": "hydration", "time_of_day": "10:00", "enabled": False}, headers=h)
    assert client.get("/reminders/due?at=10:00&weekday=2", headers=h).json() == []


def test_safety_escalation_and_ed_conservative_mode(client, new_user):
    h, _ = new_user(profile={**PROFILE, "daily_kcal_goal": 1600})
    r = client.post("/logs/meal", json={"text": "had dal but then I made myself throw up"}, headers=h)
    assert r.json()["safety"]["category"] == "eating_disorder_risk"
    plan = client.post("/plans/generate", json={"days": 2}, headers=h).json()
    assert "kcal" not in plan["plan"]["days"][0]["totals_estimate"]
    assert "eating_disorder_risk" in plan["plan"]["conservative_flags"]
    r = client.post("/education/ask", json={"question": "should I stop taking my metformin?"}, headers=h).json()
    assert r["answer"] is None and r["safety"]["category"] == "medication_change"
    events = client.get("/me/safety-events", headers=h).json()
    assert {e["category"] for e in events} >= {"eating_disorder_risk", "medication_change"}


def test_education_is_grounded(client, new_user):
    h, _ = new_user()
    r = client.post("/education/ask", json={"question": "How can I reduce salt in my cooking?"}, headers=h).json()
    assert r["grounded"] and r["citations"] and r["citations"][0]["doc_id"] == "edu-sodium"
    r = client.post("/education/ask", json={"question": "What is the best cryptocurrency?"}, headers=h).json()
    assert not r["grounded"] and r["citations"] == []


def test_clinician_workflow(client, new_user, staff):
    h, uid = new_user(profile=PROFILE)
    clin = auth(staff["clinician"]["token"])
    # not linked yet -> no access
    assert client.get(f"/clinician/patients/{uid}/summary", headers=clin).status_code == 404
    assert client.post("/me/care-team", json={"member_id": staff["clinician"]["user_id"], "role": "clinician"}, headers=h).status_code == 201
    client.post("/me/conditions", json={"code": "hypertension"}, headers=h)

    # user imports care plan: preview, then confirm
    imp = {"clinician_name": "Dr. Khan", "document_date": "2026-11-20",
           "constraints": [{"kind": "max_per_day", "params": {"nutrient": "sodium_mg", "value": 1800}},
                           {"kind": "kcal_range_per_day", "params": {"min": 1700, "max": 2000}}]}
    r = client.post("/me/care-plan/import", json=imp, headers=h).json()
    assert r["confirmed"] is False and len(r["preview"]) == 2
    saved = client.post("/me/care-plan/import", json={**imp, "confirm": True}, headers=h).json()["saved"]
    target = next(c for c in saved if c["kind"] == "kcal_range_per_day")

    patients = client.get("/clinician/patients", headers=clin).json()
    assert any(p["patient_id"] == uid and p["constraints_awaiting_review"] == 2 for p in patients)
    assert sum(1 for c in client.get("/clinician/review-queue", headers=clin).json() if c["patient_id"] == uid) == 2
    assert client.post(f"/clinician/constraints/{target['id']}/review", json={"decision": "approve"}, headers=clin).json()["status"] == "approved"
    r = client.post(f"/clinician/patients/{uid}/constraints", json={"kind": "exclude_tag", "params": {"tag": "red_meat"}, "pathway": "hypertension"}, headers=clin)
    assert r.status_code == 201
    mod = client.post(f"/clinician/constraints/{r.json()['id']}/modify", json={"params": {"tag": "beef"}}, headers=clin).json()
    assert mod["version"] == 2 and mod["supersedes"] == r.json()["id"]

    plan = client.post("/plans/generate", json={"days": 3}, headers=h).json()
    assert plan["plan"]["targets"]["kcal_range"] == [1700, 2000]
    assert "beef" in plan["plan"]["hard_constraints"]["excluded_tags"]

    # symptom report reaches clinician queue; clinician resolves it
    client.post("/me/symptoms", json={"text": "feeling dizzy in the afternoons"}, headers=h)
    events = client.get("/clinician/safety-events", headers=clin).json()
    ev = next(e for e in events if e["user_id"] == uid)
    assert client.post(f"/clinician/safety-events/{ev['id']}/resolve", json={"note": "Called patient"}, headers=clin).json()["status"] == "resolved"

    # export shared with clinician
    client.post("/logs/meal", json={"items": [{"recipe_id": "masoor_dal_roti"}], "meal_slot": "lunch"}, headers=h)
    ex = client.post("/progress/export", json={"days": 7, "share_with": [staff["clinician"]["user_id"]]}, headers=h)
    assert ex.status_code == 201, ex.text
    assert any(e["id"] == ex.json()["id"] for e in client.get("/clinician/exports", headers=clin).json())

    # withdrawing consent cuts clinician access
    client.put("/me/consents/clinician_sharing", json={"granted": False}, headers=h)
    assert client.get(f"/clinician/patients/{uid}/summary", headers=clin).status_code == 403


def test_caregiver_limited_to_meal_planning(client, new_user, staff):
    h, uid = new_user(profile=PROFILE)
    cg = auth(staff["caregiver"]["token"])
    client.post("/me/allergies", json={"allergen": "fish"}, headers=h)
    client.post("/me/care-team", json={"member_id": staff["caregiver"]["user_id"], "role": "caregiver"}, headers=h)
    r = client.post(f"/caregiver/patients/{uid}/plans/generate", json={"days": 2}, headers=cg)
    assert r.status_code == 201
    assert "hard_constraints" not in r.json()["plan"]
    assert client.get(f"/clinician/patients/{uid}/summary", headers=cg).status_code == 403
    assert client.get("/logs", headers=cg).status_code == 403


def test_rbac_and_curator_four_eyes(client, new_user, staff):
    h, _ = new_user()
    food = {"id": "test_lentil_soup", "names": {"en": "Test lentil soup"}, "category": "legume", "serving_desc": "1 bowl",
            "serving_g": 250, "nutrients": {"kcal": 150, "protein_g": 9, "carbs_g": 25, "fat_g": 1, "fiber_g": 8, "sugar_g": 2, "sodium_mg": 400, "potassium_mg": 400},
            "allergens": [], "tags": ["legume"], "source": "test fixture"}
    assert client.put("/catalog/foods/test_lentil_soup", json=food, headers=h).status_code == 403
    c1, c2 = auth(staff["curator"]["token"]), auth(staff["curator_2"]["token"])
    r = client.put("/catalog/foods/test_lentil_soup", json=food, headers=c1)
    assert r.status_code == 200 and r.json()["status"] == "draft"
    assert client.post("/catalog/foods/test_lentil_soup/status?status=approved", headers=c1).status_code == 403
    assert client.post("/catalog/foods/test_lentil_soup/status?status=approved", headers=c2).status_code == 200
    bad = {**food, "id": "bad_food", "allergens": ["unicorn"]}
    assert client.put("/catalog/foods/bad_food", json=bad, headers=c1).status_code == 422
    assert client.get("/admin/audit", headers=h).status_code == 403
    assert client.get("/admin/audit", headers=auth(staff["admin"]["token"])).status_code == 200


def test_data_export_and_deletion(client, new_user, staff):
    h, uid = new_user(profile=PROFILE)
    client.post("/logs/meal", json={"items": [{"food_id": "banana"}]}, headers=h)
    data = client.get("/me/export", headers=h).json()["data"]
    assert data["profile"]["diet_pattern"] == "omnivore" and data["log_entries"]
    assert "token_hash" not in data["user"] and "password_hash" not in data["user"]
    r = client.delete("/me", headers=h)
    assert r.status_code == 200 and r.json()["rows_removed"]["log_entries"] == 1
    assert client.get("/me", headers=h).status_code == 401
    metrics = client.get("/admin/safety-metrics", headers=auth(staff["admin"]["token"])).json()
    assert metrics["plans_failed_validation"] == 0
