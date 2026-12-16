"""Application settings (12-factor: every value can be overridden with a NUTRICARE_* env var)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="NUTRICARE_", env_file=".env", extra="ignore")

    app_name: str = "NutriCare AI"
    database_url: str = f"sqlite:///{(BASE_DIR / 'nutricare.db').as_posix()}"

    # MVP launches in one geography (PRD §11). Changing region means swapping the catalog.
    region: str = "PK"
    currency: str = "PKR"
    catalog_dir: Path = BASE_DIR / "data" / "catalog"
    education_dir: Path = BASE_DIR / "data" / "education"

    # LLM layer. "template" = deterministic text, no model needed.
    # "openai_compatible" = a vLLM/Triton server hosting a vetted Qwen or Llama instruct model.
    llm_provider: str = "template"
    llm_base_url: str = "http://localhost:8001/v1"
    llm_model: str = "Qwen/Qwen2.5-7B-Instruct"
    llm_api_key: str = "EMPTY"
    llm_timeout_s: float = 20.0

    # Safety configuration
    min_daily_kcal_user_goal: int = 1200
    max_daily_kcal_user_goal: int = 4000
    default_kcal_range: tuple[int, int] = (1800, 2400)
    emergency_guidance: str = (
        "If this could be an emergency, call your local emergency number now "
        "or go to the nearest emergency department."
    )
    crisis_guidance: str = (
        "If you might act on these thoughts or feel unsafe, please contact your local emergency "
        "number now. You can also reach out to a crisis helpline in your country or someone you trust."
    )

    # Optional features (PRD: photo logging is a future/optional capability)
    photo_logging_enabled: bool = False

    # Demo bootstrap
    seed_demo_users: bool = True
    notice_version: str = "2026-12-v1"


@lru_cache
def get_settings() -> Settings:
    return Settings()
