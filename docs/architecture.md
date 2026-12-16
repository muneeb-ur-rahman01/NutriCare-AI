# Architecture

![NutriCare AI system architecture](architecture.png)

Source: `docs/diagram/architecture.html` (re-render it with any headless browser at 1800×1370, 2× scale).

Database schema: [er-diagram.png](er-diagram.png) (source `docs/diagram/er.html`; refresh the table data with `python docs/diagram/make_er.py`, then re-render at 2240×1665, 2× scale).

```
            ┌──────────── web/ (patient SPA) ─────────────┐     /docs (staff, API)
            ▼                                             ▼
FastAPI  ── api/deps.py: bearer auth · RBAC · consent gates · tenant + care-team link checks
   │
   ├─ routes_me      onboarding, consent, profile, allergies, conditions, care-plan import, privacy rights
   ├─ routes_plans   generate / swap / shopping list / feedback
   ├─ routes_logs    meal & habit logs, feedback, progress, export, reminders
   ├─ routes_care    education RAG · clinician · caregiver
   └─ routes_admin   catalog curation · admin (staff, audit, safety metrics, retention)

Services (no web dependencies)
   safety.py ──► screens ALL free text first (versioned rules) ──► SafetyEvent + fixed response
   constraints.py  build_policy(profile, allergies, conditions, care constraints) → hard limits + targets
   recommender.py  hard filter → rank → per-day exhaustive solve (top-K × slots × portion factors)
   constraints.validate_plan  independent re-check from catalog ── fail ⇒ block + critical event
   llm.py          explain-only; output guard; template fallback      rag.py  approved docs only, citations
   nutrition.py / catalog.py / shopping.py / food_logging.py / progress.py / privacy.py

Data: SQLAlchemy (SQLite dev, PostgreSQL prod). Profile, health context, logs, images are separate tables.
```

## Request flow: generating a plan

1. Consent check (`terms_and_limits`, `profile_processing`; health data used only with `health_context`).
2. `planning_context` loads profile, allergies, conditions, effective care constraints and feedback.
3. `build_policy` produces `HardConstraints` (with a provenance label per rule), `Targets`, notices,
   conservative flags, and possibly a `blocked_reason`.
4. `generate_plan` filters recipes with `check_recipe`, scores the rest (preferences, feedback, goals, cost,
   prep time, energy fit, variety) and, for each day, picks the best combination whose scaled meals and day totals
   pass every limit.
5. `validate_plan` re-checks the result. Only then does `explain_plan` produce the rationale.
6. The stored `MealPlan` records the planner, engine and LLM/prompt versions, catalog version and validation result.

## Evaluation (PRD §10)

`python -m nutricare.evaluation.constraint_benchmark` generates more than 400 deterministic profiles plus hand-written
edge cases, and checks every plan with a checker that re-derives forbidden foods and nutrient totals straight from
the catalog JSON. **Any violation exits non-zero and blocks the release.** A mutation test (`tests/test_constraints.py`)
proves the checker detects injected violations. Last run: 406 cases, 260 plans, 5,474 meals, 0 violations, and
146 safe refusals.

## Production hardening still required

- Real identity provider (OIDC) instead of demo bearer tokens; PostgreSQL with encryption at rest; TLS termination.
- OpenTelemetry exporters (FastAPI's built-in hooks are present); alerting on `open_critical` safety events.
- Background worker / event queue (e.g., Redis) to deliver reminders; today `/reminders/due` is polled.
- Clinical review of the safety rule set, response wording and every catalog/education entry.
- Rate limiting and a hosted, evaluated LLM (Qwen/Llama via vLLM) if generative explanations are enabled.
