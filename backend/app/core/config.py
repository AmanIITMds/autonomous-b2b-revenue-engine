"""Application configuration loaded exclusively from environment variables.

Secrets are never logged. Use `settings.public_summary()` for safe diagnostics.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Autonomous B2B Revenue Engine"
    environment: Literal["development", "test", "production"] = "development"
    api_prefix: str = "/api/v1"
    log_level: str = "INFO"

    database_url: str = "sqlite:///./revenue_engine.db"
    redis_url: str | None = None

    jwt_secret_key: str = Field(default="dev-only-insecure-secret-change-me-0123456789")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 12

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    public_base_url: str = "http://localhost:8000"

    # Background jobs
    jobs_eager: bool = False  # run jobs synchronously (tests)
    jobs_max_workers: int = 4

    # Upload safety
    max_upload_bytes: int = 5 * 1024 * 1024
    max_import_rows: int = 5000

    # AI
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"
    ai_max_calls_per_minute: int = 30

    # HubSpot
    hubspot_client_id: str | None = None
    hubspot_client_secret: str | None = None
    hubspot_access_token: str | None = None
    hubspot_refresh_token: str | None = None
    hubspot_default_owner_id: str | None = None

    # Apollo
    apollo_api_key: str | None = None
    apollo_cost_per_call_usd: float = 0.03

    # Clay (table webhook integration)
    clay_api_key: str | None = None
    clay_webhook_url: str | None = None
    clay_callback_secret: str | None = None

    # Smartlead
    smartlead_api_key: str | None = None

    # n8n
    n8n_base_url: str | None = None
    n8n_api_key: str | None = None
    n8n_webhook_secret: str | None = None

    # Website research
    website_fetch_enabled: bool = True
    website_fetch_timeout_s: float = 8.0
    website_user_agent: str = "RevenueEngineBot/1.0 (+https://github.com/AmanIITMds/autonomous-b2b-revenue-engine)"

    # Outbound compliance
    default_daily_send_limit: int = 50
    company_postal_address: str = "Demo Company, 1 Example Street, Example City"

    @field_validator("database_url")
    @classmethod
    def _normalize_db_url(cls, v: str) -> str:
        # Render/Heroku style URLs -> SQLAlchemy psycopg3 driver
        if v.startswith("postgres://"):
            v = "postgresql://" + v[len("postgres://"):]
        if v.startswith("postgresql://"):
            v = "postgresql+psycopg://" + v[len("postgresql://"):]
        return v

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def provider_configured(self, provider: str) -> bool:
        return {
            "gemini": bool(self.gemini_api_key),
            "hubspot": bool(self.hubspot_access_token or (self.hubspot_client_id and self.hubspot_client_secret and self.hubspot_refresh_token)),
            "apollo": bool(self.apollo_api_key),
            "clay": bool(self.clay_webhook_url),
            "smartlead": bool(self.smartlead_api_key),
            "n8n": bool(self.n8n_base_url),
            "postgresql": self.is_postgres,
            "redis": bool(self.redis_url),
        }.get(provider, False)

    def validate_production(self) -> None:
        if self.environment == "production":
            if self.jwt_secret_key.startswith("dev-only") or len(self.jwt_secret_key) < 32:
                raise RuntimeError("JWT_SECRET_KEY must be set to a strong random value (>=32 chars) in production")
            if not self.is_postgres:
                raise RuntimeError("DATABASE_URL must point to PostgreSQL in production")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
