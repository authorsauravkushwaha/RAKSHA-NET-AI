"""
RAKSHA-NET AI — application configuration.

All settings come from environment variables (optionally via a .env file).
Nothing secret is hardcoded. See `.env.example` at the repository root.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent
REPO_ROOT = BASE_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    # --- Core ---
    app_name: str = "RAKSHA-NET AI"
    environment: str = "development"          # development | staging | production
    country_profile: str = "IN"               # see app/core/country.py
    database_url: str = f"sqlite:///{BASE_DIR / 'rakshanet.db'}"
    secret_key: str = "dev-only-change-me-in-production"
    access_token_minutes: int = 60 * 12
    refresh_token_days: int = 14
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    log_level: str = "INFO"

    # --- Risk thresholds (configurable, percent 0-100) ---
    risk_threshold_moderate: int = 26
    risk_threshold_high: int = 51
    risk_threshold_critical: int = 76

    # --- Routing ---
    # When unset, the haversine fallback provider is used and every route is
    # explicitly labelled as `provider="fallback-haversine", live=False`.
    osrm_url: str = ""                        # e.g. "https://router.project-osrm.org"
    routing_timeout_seconds: float = 4.0

    # --- MQTT / IoT ---
    mqtt_host: str = ""                       # empty => MQTT adapter in stub/log mode
    mqtt_port: int = 1883
    mqtt_topic_prefix: str = "rakshanet"

    # --- Country configuration overrides (optional JSON, see country.py) ---
    country_config_path: str = ""

    @field_validator("secret_key")
    @classmethod
    def _secret_key_strength(cls, v: str) -> str:
        if v == "dev-only-change-me-in-production":
            # Allowed for local development; never used in production because
            # we enforce a check in validate_production() below.
            return v
        if len(v) < 24:
            raise ValueError("SECRET_KEY must be at least 24 characters")
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    def validate_production(self) -> None:
        if self.is_production and self.secret_key == "dev-only-change-me-in-production":
            raise RuntimeError(
                "SECRET_KEY is set to the development default. "
                "Set a strong SECRET_KEY before starting in production."
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
