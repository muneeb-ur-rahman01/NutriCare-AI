import os
import tempfile
from pathlib import Path

# Isolated database per test session; must be set before nutricare modules are imported.
_tmp = Path(tempfile.mkdtemp(prefix="nutricare-test-"))
os.environ["NUTRICARE_DATABASE_URL"] = f"sqlite:///{(_tmp / 'test.db').as_posix()}"
os.environ["NUTRICARE_SEED_DEMO_USERS"] = "false"
os.environ["NUTRICARE_LLM_PROVIDER"] = "template"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from nutricare.db import Base, SessionLocal, engine  # noqa: E402
from nutricare.main import app  # noqa: E402
from nutricare.seed import load_catalog, seed_demo  # noqa: E402

ALL_CONSENTS = ["terms_and_limits", "profile_processing", "health_context", "food_logs", "clinician_sharing",
                "caregiver_sharing", "progress_export"]


@pytest.fixture(scope="session")
def staff():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        load_catalog(db)
        return seed_demo(db)


@pytest.fixture(scope="session")
def client(staff):
    with TestClient(app) as c:
        yield c


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def new_user(client):
    def make(name="Test User", consents=ALL_CONSENTS, profile=None):
        import uuid
        email = f"user-{uuid.uuid4().hex[:10]}@example.com"
        r = client.post("/auth/register", json={"display_name": name, "email": email, "password": "s3cure-pass",
                                                 "consents": ["terms_and_limits", "profile_processing"]})
        assert r.status_code == 201, r.text
        r = client.post("/auth/login", json={"email": email, "password": "s3cure-pass"})
        assert r.status_code == 200, r.text
        h = auth(r.json()["token"])
        for s in consents:
            assert client.put(f"/me/consents/{s}", json={"granted": True}, headers=h).status_code == 200
        if profile is not None:
            r = client.put("/me/profile", json=profile, headers=h)
            assert r.status_code == 200, r.text
        return h, client.get("/me", headers=h).json()["id"]
    return make
