# Open decisions (PRD §13) and the defaults used in this MVP

| PRD open decision | Default chosen here | How to change |
|---|---|---|
| Geography and cuisine for the first release | Pakistan / North-Indian home cooking, PKR costs, Urdu + Roman-Urdu food names | Replace `data/catalog/*.json`, set `NUTRICARE_REGION` / `NUTRICARE_CURRENCY` |
| Disease-management pathways in scope; who approves | `type2_diabetes`, `hypertension`. Only linked clinicians can approve targets | `SUPPORTED_PATHWAYS` in `services/constraints.py` |
| Food composition database & recipe sources | Approximate USDA FoodData Central (SR Legacy) values, demo recipes. **Must be replaced by licensed, curator-verified data** | Curator API (`PUT /catalog/foods/{id}`, then approval by a second curator) |
| Integrations (wearables, pharmacies, grocery, EHR) | None in MVP. Photo logging stubbed behind `NUTRICARE_PHOTO_LOGGING_ENABLED` | Future releases |
| Age groups at launch and extra safeguards | Adults by default. `under_18` triggers the conservative flow (no weight/calorie goals, clinician notice) | `build_policy` |

## Other design decisions

- **User-reported restrictions apply immediately, user-reported targets do not.** A restriction can only make a plan
  more conservative, so waiting for review would only add risk. Calorie or nutrient *targets* need clinician approval.
- **Kidney disease and heart failure block planning** until a clinician adds limits: a general plan (high in
  potassium from dal and spinach, unrestricted fluid) could itself cause harm.
- **Spices are not modelled.** Users with mustard or celery allergies get an explicit warning to check spice blends.
- **Refusal over guessing.** When no recipe combination satisfies every rule, the API returns 422 with guidance rather
  than relaxing anything.
- **Portion scaling** is uniform per day in steps of 0.75 / 1.0 / 1.25 / 1.5×, and every step is re-checked against limits.
- **LLM off by default** (`template` provider), so the system is fully deterministic and testable without a GPU.
