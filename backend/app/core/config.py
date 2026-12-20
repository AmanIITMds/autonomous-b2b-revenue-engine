"""Application configuration loaded exclusively from environment variables.

Do not log settings or provider credentials.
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
    jwt_algorithm: Literal["HS256"] = "HS256"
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
    n8n_trigger_token: str | None = None
    n8n_api_key: str | None = None
    n8n_webhook_secret: str | None = None

    # Website research
    website_fetch_enabled: bool = False
    smartlead_webhook_secret: str | None = None
    enable_live_outbound: bool = False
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

    @property
    def sandbox(self) -> bool:
        return self.environment != "production" and not self.website_fetch_enabled and not any(
            self.provider_configured(p) for p in ("gemini", "hubspot", "apollo", "clay", "smartlead", "n8n")
        )

    def validate_production(self) -> None:
        if self.environment == "production":
            if self.jwt_secret_key.lower().strip().startswith(("dev-only", "replace", "change")) or len(self.jwt_secret_key) < 32:
                raise RuntimeError("JWT_SECRET_KEY must be set to a strong random value (>=32 chars) in production")
            if self.n8n_base_url and not self.n8n_trigger_token:
                raise RuntimeError("Configure N8N_TRIGGER_TOKEN for the authenticated webhook")
            for url in (self.n8n_base_url, self.clay_webhook_url):
                if url and not url.startswith("https://"):
                    raise RuntimeError("Use HTTPS for provider endpoints")
            if self.website_fetch_enabled:
                raise RuntimeError("Direct website fetching requires isolated egress. Disable it in production.")
            if self.enable_live_outbound and (
                not self.smartlead_api_key or not self.smartlead_webhook_secret
                or not self.public_base_url.startswith("https://")
                or self.company_postal_address.startswith("Demo") or not self.company_postal_address.strip()
            ):
                raise RuntimeError("Live outreach requires Smartlead, signed callbacks, HTTPS and a postal address")
            for secret in (self.clay_callback_secret, self.smartlead_webhook_secret, self.n8n_webhook_secret):
                if secret and len(secret.strip()) < 32:
                    raise RuntimeError("Callback secrets must contain at least 32 characters")
            if not self.is_postgres:
                raise RuntimeError("DATABASE_URL must point to PostgreSQL in production")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
