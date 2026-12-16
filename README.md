# NutriCare AI — Personalized Nutrition & Disease Management (MVP)

Python/FastAPI implementation of the NutriCare AI PRD v1.0. Deterministic nutrition, constraint and
safety services surround an optional LLM that only *explains* already-validated plans.

> **Not a medical device.** NutriCare AI gives general nutrition support. It does not diagnose, treat,
> prescribe therapeutic diets on its own, or advise on medication. The seeded food catalog and education
> content are **demo fixtures** and must be verified by a nutrition content curator and approved by a
> registered dietitian before clinical use.

## Quick start

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (source .venv/bin/activate on macOS/Linux)
pip install -r requirements-dev.txt
uvicorn nutricare.main:app --reload
```

### Web

| URL | What |
|---|---|
| `/` , `/features`, `/about` | Public website: Home, Features (with the live role/permission matrix), About us |
| `/register` → `/app/#/register` | Patient self-registration (name, email, password, consents). No session is issued. |
| `/login` → `/app/#/login` | Sign-in for every role. After registering, the email is pre-filled. |
| `/app/` | The application. Navigation and pages are built from the signed-in user's permissions. |
| `/docs` | Interactive API reference |

Static files live in `web/site/` (public pages) and `web/app/` (application).

### Authentication

- Passwords: PBKDF2-SHA256 (390k iterations, per-user salt). Minimum 8 characters, mixing letters with numbers or symbols.
- Sessions: `POST /auth/login` returns a 14-day bearer token (`ncs_…`); `POST /auth/logout`, `POST /auth/logout-all`.
- Lockout: 5 failed sign-ins lock the account for 15 minutes (HTTP 423). Admins can unlock.
- `POST /auth/change-password` ends every other session. Admin role changes, deactivation and password resets end all of that user's sessions.
- Self-registration only creates **patient** accounts. Clinician, caregiver, curator and admin accounts are created by an administrator (`POST /admin/users`, or **Users & roles** in the app). That call returns a one-time temporary password and an API token (`nc_…`) for integrations.

### Authorization (RBAC)

Every endpoint declares the permission it needs (`require_permission(...)` in `api/deps.py`; catalog in `services/rbac.py`). Patient data also needs an active care-team link plus the patient's sharing consent, and all queries are tenant-scoped. `tests/test_rbac.py` checks that every route requires sign-in and that each role gets exactly the access it should.

| Permission | Patient | Caregiver | Clinician | Curator | Admin |
|---|:-:|:-:|:-:|:-:|:-:|
| `self:manage` (own profile, plans, logs, consents, care team) | ✓ | | | | |
| `patients:meal_planning` (plans/shopping for linked patients) | | ✓ | | | |
| `patients:clinical` (summaries, clinical limits, constraint review) | | | ✓ | | |
| `safety:review` (safety queue) | | | ✓ | | |
| `education:read` | ✓ | ✓ | ✓ | ✓ | ✓ |
| `catalog:read` | ✓ | ✓ | ✓ | ✓ | ✓ |
| `catalog:write` | | | | ✓ | |
| `catalog:approve` (four-eyes: never your own edit) | | | | ✓ | ✓ |
| `users:manage`, `audit:read`, `metrics:read`, `retention:run` | | | | | ✓ |

### Records (audit)

Every API call is written to the audit log (`api_request`, with actor, route, status code, IP and duration), and so is every denied request (`forbidden`). Domain events are recorded too: registration, sign-in, failed sign-in, lockout, password changes, consent changes, data access, plan generation, catalog changes and admin actions. Administrators browse the log in **Audit log** (filters: security, data & actions, API requests, action name; paginated) or via `GET /admin/audit`.

### Demo accounts

On first start the catalog is loaded and a demo organisation is created. Demo staff emails are `admin@`, `clinician@`, `curator@`, `curator2@` and `caregiver@nutricare.demo`. Their random passwords and API tokens are written to `demo_tokens.json` (git-ignored). Patients create their own accounts on the register page.

```bash
pytest                                                    # 75 tests
python -m nutricare.evaluation.constraint_benchmark       # release gate (PRD §10)
```

## What's implemented (MVP scope, PRD §11)

| Area | Where |
|---|---|
| Onboarding: product limits, privacy notice, per-scope consent | `api/routes_me.py`, `api/deps.py` |
| Profile: diet, religious/cultural prefs, allergies, budget, equipment, schedule, goals (FR-01) | `routes_me.py`, `schemas.py` |
| Health context + care-plan constraints with provenance, two-step care-plan import (FR-02) | `routes_me.py`, `models.CareConstraint` |
| Curated, versioned food/recipe catalog with sources, four-eyes approval (FR-03) | `data/catalog/`, `api/routes_admin.py` |
| Deterministic hard-constraint engine + independent re-validation (FR-04) | `services/constraints.py` |
| Hybrid rules + ranking 7-day planner, portions, substitutions, ingredient swaps (FR-04/05/06) | `services/recommender.py` |
| Shopping list with local names and cost estimate (FR-06) | `services/shopping.py` |
| Text / quick-select meal logging with confidence labels and correction; habit logging (FR-07) | `services/food_logging.py`, `api/routes_logs.py` |
| Progress trends, adherence estimates, missing-data markers, user-controlled reminders (FR-08) | `services/progress.py` |
| Clinician review/approve/modify (versioned) constraints, safety queue (FR-09) | `api/routes_care.py` |
| Safety escalation: self-harm, anaphylaxis, acute symptoms, eating-disorder cues, medication-change requests, allergy conflicts (FR-10) | `services/safety.py` |
| User-approved progress export shared with linked clinicians (FR-11) | `routes_logs.py` |
| Grounded education RAG with citations (BM25 default, Qdrant + BGE-M3 optional) | `services/rag.py`, `data/education/` |
| LLM explanation layer (vLLM/Triton OpenAI-compatible) with output guard + template fallback | `services/llm.py`, `prompts/` |
| RBAC (user, clinician, caregiver, curator, admin), tenant isolation, audit log, data export/deletion, retention | `api/deps.py`, `services/privacy.py` |

Photo logging is behind a feature flag and returns 501 (PRD: optional / future release).

## Key safety properties (PRD §7)

1. Hard constraints (allergens incl. "may contain", intolerances, diet pattern, volunteered religious
   preferences, explicit exclusions, clinician limits) are applied **before** ranking and checked again on the
   finished plan from raw catalog data. A failed final validation blocks the plan and logs a critical event.
2. Preference ranking never relaxes a hard constraint. If nothing fits, the API refuses with an explanation
   instead of guessing.
3. Restrictions reported by the user apply immediately (they only make plans safer). **Numeric targets** (kcal range,
   minimums) apply only after clinician approval, and only for supported pathways (`type2_diabetes`, `hypertension`).
4. High-risk context (pregnancy, minors, insulin/sulfonylurea, ED history, …) without clinician input → general
   plan, no personal targets, "ask your clinician" notice. Kidney disease / heart failure → plan blocked until a
   clinician sets limits.
5. User calorie goals outside 1200–4000 kcal are rejected. Eating-disorder cues switch the user to a conservative
   mode (no calorie numbers, no weight goals) until a clinician clears it.
6. The LLM never produces nutrient numbers, medication guidance, cure claims or excluded foods; violations fall back
   to deterministic text. All nutrient values are rounded and labelled as estimates.

## Configuration

See `.env.example`. Notable: `NUTRICARE_DATABASE_URL` (PostgreSQL in production),
`NUTRICARE_LLM_PROVIDER=openai_compatible` + `NUTRICARE_LLM_BASE_URL` for a vLLM server, `NUTRICARE_RAG_BACKEND=qdrant`.

More detail: [docs/architecture.md](docs/architecture.md), [docs/decisions.md](docs/decisions.md).
