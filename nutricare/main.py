"""NutriCare AI API entrypoint.  Run:  uvicorn nutricare.main:app --reload"""
from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import models
from .api import routes_admin, routes_auth, routes_care, routes_logs, routes_me, routes_plans
from .api.deps import resolve_user
from .config import BASE_DIR, get_settings
from .db import Base, SessionLocal, engine, migrate_sqlite_columns
from .seed import ensure_demo_staff_credentials, load_catalog, seed_demo

log = logging.getLogger("nutricare")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    added = migrate_sqlite_columns()
    if added:
        log.info("Migrated columns: %s", ", ".join(added))
    with SessionLocal() as db:
        n = load_catalog(db)
        if n:
            log.info("Loaded %d catalog items", n)
        if seed_demo(db):
            log.info("Demo tenant created%s", "; staff credentials written to demo_tokens.json" if settings.seed_demo_users else "")
        elif settings.seed_demo_users and ensure_demo_staff_credentials(db):
            log.info("Demo staff given email/password sign-in; see demo_tokens.json")
    yield


settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Personalized nutrition & disease-management support. Deterministic constraint and safety services "
                "surround an optional LLM explanation layer. Not a medical device; does not diagnose or treat.",
    lifespan=lifespan,
)


_NOT_AUDITED = ("/app", "/site", "/docs", "/redoc", "/openapi.json", "/health", "/favicon")
_PUBLIC_PAGES = {"/", "/about", "/features", "/login", "/register"}


def _record_request(authorization: str | None, method: str, route: str, params: dict, status: int,
                    ip: str | None, ms: float) -> None:
    """Every API call is recorded: who, what route, which record ids, outcome, where from. Never bodies."""
    with SessionLocal() as db:
        actor = resolve_user(db, authorization) if authorization else None
        subject = params.get("patient_id") or params.get("uid")
        common = dict(tenant_id=actor.tenant_id if actor else None, actor_id=actor.id if actor else None,
                      actor_role=actor.role if actor else "anonymous", resource_type=route.strip("/").split("/")[0] or "root",
                      resource_id=next((v for k, v in params.items() if k not in ("patient_id", "uid")), None),
                      subject_user_id=subject, ip=ip, status_code=status)
        db.add(models.AuditLog(action="api_request", detail={"method": method, "route": route, "params": params, "ms": round(ms, 1)}, **common))
        if status == 403 and actor is not None:
            db.add(models.AuditLog(action="forbidden", detail={"method": method, "route": route}, **common))
        db.commit()


@app.middleware("http")
async def audit_and_security_headers(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    ms = (time.perf_counter() - start) * 1000
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Cache-Control"] = "no-store"
    path = request.url.path
    if not path.startswith(_NOT_AUDITED) and path not in _PUBLIC_PAGES and request.method != "OPTIONS":
        route = getattr(request.scope.get("route"), "path", path)
        try:
            await run_in_threadpool(_record_request, request.headers.get("authorization"), request.method, route,
                                    dict(request.path_params), response.status_code,
                                    request.client.host if request.client else None, ms)
        except Exception:  # auditing must never break the request, but failures are logged loudly
            log.exception("audit write failed for %s %s", request.method, path)
    # Log method/path/status/latency only: never bodies, which may hold health data.
    log.info("%s %s %s %.1fms", request.method, path, response.status_code, ms)
    return response


@app.get("/health", tags=["ops"])
def health():
    return {"status": "ok", "region": settings.region, "llm_provider": settings.llm_provider}


app.include_router(routes_auth.router)
app.include_router(routes_me.router)
app.include_router(routes_plans.router)
app.include_router(routes_logs.router)
app.include_router(routes_care.router)
app.include_router(routes_care.clin)
app.include_router(routes_care.care)
app.include_router(routes_admin.cat)
app.include_router(routes_admin.adm)

_web = BASE_DIR / "web"
_site = _web / "site"
if (_web / "app").exists():
    app.mount("/app", StaticFiles(directory=_web / "app", html=True), name="app")
if _site.exists():
    app.mount("/site", StaticFiles(directory=_site), name="site")

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(_site / "index.html")

    @app.get("/features", include_in_schema=False)
    def features():
        return FileResponse(_site / "features.html")

    @app.get("/about", include_in_schema=False)
    def about():
        return FileResponse(_site / "about.html")

    @app.get("/login", include_in_schema=False)
    def login_page():
        return RedirectResponse("/app/#/login")

    @app.get("/register", include_in_schema=False)
    def register_page():
        return RedirectResponse("/app/#/register")
