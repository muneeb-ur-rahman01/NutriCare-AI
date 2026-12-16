"""Load the curated catalog into the database and (optionally) create demo accounts."""
from __future__ import annotations

import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import models
from .config import BASE_DIR, get_settings
from .services import catalog

DEMO_TOKENS_FILE = BASE_DIR / "demo_tokens.json"


def load_catalog(db: Session) -> int:
    s = get_settings()
    if db.scalar(select(func.count()).select_from(models.FoodItem)):
        return 0
    foods = json.loads((s.catalog_dir / "foods.json").read_text(encoding="utf-8"))
    for f in foods["foods"]:
        db.add(models.FoodItem(
            id=f["id"], version=1, names=f["names"], category=f["category"], serving_desc=f["serving_desc"],
            serving_g=f["serving_g"], nutrients=f["nutrients"], allergens=f["allergens"], tags=f["tags"],
            cost_per_serving=f.get("cost_per_serving"), source=foods["source"], source_ref=f.get("source_ref"),
            status="approved", updated_by="seed",
        ))
    recipes = json.loads((s.catalog_dir / "recipes.json").read_text(encoding="utf-8"))
    for r in recipes["recipes"]:
        db.add(models.Recipe(
            id=r["id"], version=1, name=r["name"], names=r.get("names", {}), meal_types=r["meal_types"],
            ingredients=r["ingredients"], steps=r.get("steps", []), cultural_tags=r.get("cultural_tags", []),
            equipment=r.get("equipment", []), prep_minutes=r.get("prep_minutes", 30), status="approved",
            source="NutriCare demo fixture", updated_by="seed",
        ))
    db.commit()
    catalog.invalidate()
    return len(foods["foods"]) + len(recipes["recipes"])


DEMO_STAFF = [("admin", "Demo Admin", "admin@nutricare.demo"), ("clinician", "Dr. Demo Dietitian", "clinician@nutricare.demo"),
              ("curator", "Demo Curator", "curator@nutricare.demo"), ("curator", "Demo Curator 2", "curator2@nutricare.demo"),
              ("caregiver", "Demo Caregiver", "caregiver@nutricare.demo")]


def _demo_password() -> str:
    import secrets
    return f"Demo-{secrets.token_urlsafe(6)}-{secrets.randbelow(90) + 10}"


def seed_demo(db: Session) -> dict | None:
    """Creates a demo tenant with admin, clinician, two curators and a caregiver.
    Their email/password and API token are written once to demo_tokens.json (git-ignored)."""
    from datetime import datetime, timezone

    from .api.deps import new_token
    from .services.auth import hash_password

    if db.scalar(select(func.count()).select_from(models.Tenant)):
        return None
    tenant = models.Tenant(name="Demo Clinic", region=get_settings().region)
    db.add(tenant)
    db.flush()
    tokens: dict = {"tenant_id": tenant.id}
    for role, name, email in DEMO_STAFF:
        token, h = new_token()
        password = _demo_password()
        u = models.User(tenant_id=tenant.id, role=role, display_name=name, token_hash=h, email=email,
                        password_hash=hash_password(password), failed_logins=0, password_changed_at=datetime.now(timezone.utc))
        db.add(u)
        db.flush()
        key = role if role not in tokens else f"{role}_2"
        tokens[key] = {"user_id": u.id, "email": email, "password": password, "token": token}
    db.commit()
    if get_settings().seed_demo_users:
        DEMO_TOKENS_FILE.write_text(json.dumps(tokens, indent=2), encoding="utf-8")
    return tokens


def ensure_demo_staff_credentials(db: Session) -> bool:
    """Upgrade path for databases created before email/password sign-in: give demo staff a login."""
    from .services.auth import hash_password

    if not DEMO_TOKENS_FILE.exists():
        return False
    data = json.loads(DEMO_TOKENS_FILE.read_text(encoding="utf-8"))
    changed = False
    emails = {key: email for key, email in zip(["admin", "clinician", "curator", "curator_2", "caregiver"], [e for _, _, e in DEMO_STAFF])}
    for key, email in emails.items():
        entry = data.get(key)
        if not isinstance(entry, dict):
            continue
        u = db.get(models.User, entry["user_id"])
        if u is None or u.email:
            continue
        password = _demo_password()
        u.email, u.password_hash, u.failed_logins = email, hash_password(password), 0
        entry.update({"email": email, "password": password})
        changed = True
    if changed:
        db.commit()
        DEMO_TOKENS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return changed
