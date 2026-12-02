"""Application settings (12-factor: everything from environment variables; never hard-code secrets)."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "AI Operations OS API"
    environment: str = Field("development", description="development | test | production")
    database_url: str = "postgresql+psycopg://aiops:aiops@localhost:5432/aiops"
    jwt_secret: str = "dev-only-insecure-secret-change-me"  # noqa: S105 - overridden in every deployed env
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    allowed_origins: str = "http://localhost:3000"
    app_db_role: str = "aiops_app"
    max_upload_mb: int = 10
    max_document_mb: int = 2
    rate_limit_default: str = "120/minute"
    rate_limit_login: str = "10/minute"
    llm_api_key: str = ""
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_model: str = "openai/gpt-oss-20b"
    llm_fallback_model: str = "openai/gpt-oss-120b"
    llm_mode: str = "auto"  # auto | llm | fallback
    llm_timeout_s: float = 25.0
    git_sha: str = "dev"

    @property
    def sqlalchemy_url(self) -> str:
        """Normalise provider URLs (postgres://, postgresql://) to the psycopg3 driver."""
        url = self.database_url
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix) :]
        return url

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.is_production and s.jwt_secret.startswith("dev-only"):
        raise RuntimeError("JWT_SECRET must be set in production")
    return s
