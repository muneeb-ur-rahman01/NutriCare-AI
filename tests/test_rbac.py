"""Authentication, authorization (RBAC) and record-keeping tests."""
import re

import pytest
from nutricare.main import app
from nutricare.services import rbac
from tests.conftest import auth

PUBLIC = {("GET", "/health"), ("GET", "/onboarding/notice"), ("POST", "/auth/register"), ("POST", "/auth/login"), ("GET", "/auth/rbac")}


def api_routes():
    """Every documented API operation (the OpenAPI schema is generated from the live route table)."""
    for path, ops in app.openapi()["paths"].items():
        for method in ops:
            yield method.upper(), path


def test_every_non_public_route_requires_authentication(client):
    checked = 0
    for method, path in api_routes():
        if (method, path) in PUBLIC:
            continue
        url = re.sub(r"\{[^}]+\}", "x", path)
        r = client.request(method, url, json={})
        assert r.status_code == 401, f"{method} {path} returned {r.status_code} without credentials"
        checked += 1
    assert checked > 50


def test_matrix_only_uses_known_permissions():
    for role, perms in rbac.ROLE_PERMISSIONS.items():
        assert perms <= rbac.PERMISSIONS.keys(), role
    assert rbac.has_permission("admin", "users:manage") and not rbac.has_permission("clinician", "users:manage")
    with pytest.raises(ValueError):
        from nutricare.api.deps import require_permission
        require_permission("does:not_exist")


# (method, path, body, allowed roles) — one representative endpoint per permission
CASES = [
    ("GET", "/plans/current", None, {"user"}),
    ("GET", "/clinician/patients", None, {"clinician"}),
    ("GET", "/clinician/safety-events", None, {"clinician"}),
    ("GET", "/caregiver/patients", None, {"caregiver"}),
    ("GET", "/catalog/foods", None, {"user", "clinician", "caregiver", "curator", "admin"}),
    ("PUT", "/catalog/foods/rbac_probe", {"id": "rbac_probe", "names": {"en": "Probe"}, "category": "legume", "serving_desc": "1",
                                          "serving_g": 10, "nutrients": {k: 0 for k in ("kcal", "protein_g", "carbs_g", "fat_g", "fiber_g", "sugar_g", "sodium_mg", "potassium_mg")},
                                          "source": "test"}, {"curator"}),
    ("GET", "/admin/users", None, {"admin"}),
    ("GET", "/admin/audit", None, {"admin"}),
    ("GET", "/admin/overview", None, {"admin"}),
    ("GET", "/admin/roles", None, {"admin"}),
]


@pytest.mark.parametrize("method,path,body,allowed", CASES)
def test_role_enforcement(client, new_user, staff, method, path, body, allowed):
    patient_h, _ = new_user()
    headers = {"user": patient_h, "clinician": auth(staff["clinician"]["token"]), "caregiver": auth(staff["caregiver"]["token"]),
               "curator": auth(staff["curator"]["token"]), "admin": auth(staff["admin"]["token"])}
    for role, h in headers.items():
        r = client.request(method, path, json=body, headers=h)
        if role in allowed:
            assert r.status_code not in (401, 403), f"{role} should access {method} {path}: {r.status_code} {r.text}"
        else:
            assert r.status_code == 403, f"{role} must NOT access {method} {path}: {r.status_code}"
            assert r.json()["detail"]["error"] == "forbidden"


def test_patient_cannot_self_register_as_staff(client):
    r = client.post("/auth/register", json={"display_name": "X", "email": "sneaky@example.com", "password": "pass-1234",
                                            "consents": ["terms_and_limits", "profile_processing"], "role": "admin"})
    assert r.status_code == 201
    login = client.post("/auth/login", json={"email": "sneaky@example.com", "password": "pass-1234"}).json()
    assert login["role"] == "user" and "users:manage" not in login["permissions"]


def test_account_lockout_after_failed_logins(client):
    client.post("/auth/register", json={"display_name": "Lock", "email": "lock@example.com", "password": "pass-1234",
                                        "consents": ["terms_and_limits", "profile_processing"]})
    for _ in range(5):
        assert client.post("/auth/login", json={"email": "lock@example.com", "password": "wrong-0000"}).status_code == 401
    r = client.post("/auth/login", json={"email": "lock@example.com", "password": "pass-1234"})
    assert r.status_code == 423 and "locked" in r.json()["detail"]


def test_change_password_revokes_other_sessions(client):
    body = {"display_name": "Pw", "email": "pw@example.com", "password": "pass-1234", "consents": ["terms_and_limits", "profile_processing"]}
    client.post("/auth/register", json=body)
    a = auth(client.post("/auth/login", json={"email": body["email"], "password": "pass-1234"}).json()["token"])
    b = auth(client.post("/auth/login", json={"email": body["email"], "password": "pass-1234"}).json()["token"])
    assert client.post("/auth/change-password", json={"current_password": "nope-0000", "new_password": "newpass-99"}, headers=a).status_code == 400
    r = client.post("/auth/change-password", json={"current_password": "pass-1234", "new_password": "newpass-99"}, headers=a)
    assert r.status_code == 200 and r.json()["other_sessions_ended"] == 1
    assert client.get("/me", headers=a).status_code == 200
    assert client.get("/me", headers=b).status_code == 401
    assert client.post("/auth/login", json={"email": body["email"], "password": "newpass-99"}).status_code == 200


def test_admin_user_management(client, staff):
    admin = auth(staff["admin"]["token"])
    r = client.post("/admin/users", json={"display_name": "New Dietitian", "email": "rd@nutricare.demo", "role": "clinician"}, headers=admin)
    assert r.status_code == 201 and r.json()["temporary_password"]
    uid, temp = r.json()["id"], r.json()["temporary_password"]
    tok = client.post("/auth/login", json={"email": "rd@nutricare.demo", "password": temp}).json()["token"]
    assert client.get("/clinician/patients", headers=auth(tok)).status_code == 200
    # role change takes effect immediately and ends sessions
    assert client.patch(f"/admin/users/{uid}", json={"role": "curator"}, headers=admin).json()["role"] == "curator"
    assert client.get("/clinician/patients", headers=auth(tok)).status_code == 401
    # deactivate blocks sign-in
    client.patch(f"/admin/users/{uid}", json={"is_active": False}, headers=admin)
    assert client.post("/auth/login", json={"email": "rd@nutricare.demo", "password": temp}).status_code == 403
    # guard rails
    assert client.patch(f"/admin/users/{staff['admin']['user_id']}", json={"role": "curator"}, headers=admin).status_code == 422
    users = client.get("/admin/users", headers=admin).json()
    patient = next(u for u in users if u["role"] == "user")
    assert client.patch(f"/admin/users/{patient['id']}", json={"role": "admin"}, headers=admin).status_code == 422
    assert client.patch("/admin/users/not-in-tenant", json={"is_active": False}, headers=admin).status_code == 404


def test_every_request_is_recorded(client, new_user, staff):
    h, uid = new_user()
    client.get("/me", headers=h)
    client.get("/admin/users", headers=h)  # forbidden attempt
    admin = auth(staff["admin"]["token"])
    rows = client.get(f"/admin/audit?actor_id={uid}&limit=200", headers=admin).json()["items"]
    actions = [r["action"] for r in rows]
    assert "api_request" in actions and "forbidden" in actions and "login" in actions
    req = next(r for r in rows if r["action"] == "api_request" and r["detail"]["route"] == "/me")
    assert req["status_code"] == 200 and req["actor_role"] == "user" and req["ip"]
    sec = client.get("/admin/audit?kind=security&limit=500", headers=admin).json()
    assert sec["total"] >= 1 and all(r["action"] != "api_request" for r in sec["items"])
    ov = client.get("/admin/overview", headers=admin).json()
    assert ov["last_24h"]["logins"] >= 1 and ov["users_by_role"]["user"] >= 1
