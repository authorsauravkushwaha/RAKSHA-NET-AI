"""
RAKSHA-NET AI — application configuration.

All settings come from environment variables (optionally via a .env file).
Nothing secret is hardcoded. See `.env.example` at the repository root.
"""
from __future__ import annotations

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

    # --- Risk model (v2) ---
    # JSON overrides for factor weights and environmental breakpoints. Empty means
    # the documented engineering defaults in services/risk_engine.py are used.
    risk_weight_overrides: str = ""            # e.g. '{"speeding_severe": 35}'
    risk_env_thresholds: str = ""              # e.g. '{"visibility_poor_m": 150}'
    # Optional path to a fitted calibration (isotonic knots). Empty = disabled;
    # see ai-engine/training/artifacts/calibration.json and the model card.
    risk_calibration_path: str = ""

    # --- Incident verification hardening ---
    # Freshness window: evidence older than this cannot corroborate a new incident.
    evidence_freshness_seconds: int = 300
    # Per-device shared secrets (JSON {device_id: secret}) used to check the
    # HMAC-SHA256 signature on device evidence. Empty => signatures are recorded
    # but not required.
    evidence_device_secrets: str = ""
    # When true, unsigned or badly signed device evidence is ignored entirely.
    require_signed_evidence: bool = False

    # --- Routing ---
    routing_circuity_factor: float = 1.35

    # --- LifeBridge hospital scoring (configurable, unvalidated defaults) ---
    hospital_scoring_weights: str = ""         # JSON {"time":0.4,"trauma":0.3,...}
    hospital_reference_eta_minutes: float = 30.0
    hospital_capability_freshness_days: int = 90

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

    # --- Redis (OTP / sessions / rate limit / cache) ---
    redis_url: str = ""                       # e.g. redis://localhost:6379/0 ; empty => dev shim

    # --- MongoDB (flexible documents: evidence blobs, unstructured payloads) ---
    mongo_url: str = ""                       # e.g. mongodb://localhost:27017 ; empty => disabled
    mongo_db: str = "rakshanet"

    # --- Cassandra (high-volume append-only telemetry time-series) ---
    cassandra_hosts: str = ""                 # comma-separated, e.g. cassandra1,cassandra2 ; empty => disabled
    cassandra_keyspace: str = "rakshanet"

    # --- Elasticsearch (typo-tolerant global search) ---
    elasticsearch_url: str = ""               # e.g. http://localhost:9200 ; empty => local fuzzy fallback

    # --- Neo4j (relationship graph: sensors-segments-incidents-assets) ---
    neo4j_uri: str = ""                       # e.g. bolt://localhost:7687 ; empty => disabled
    neo4j_user: str = "neo4j"
    neo4j_password: str = ""

    # --- Data bootstrap ---
    # Demo dataset (known-password accounts, simulated roads, ambulances, hospitals).
    # Defaults ON outside production, forced OFF in production unless explicitly enabled
    # for a staging-style demo on a throwaway database.
    seed_demo_data: bool = True
    bootstrap_admin_email: str = ""           # first SYSTEM_ADMIN in production
    bootstrap_admin_password: str = ""

    # --- HTTP hardening ---
    hsts_enabled: bool = False                # set true behind TLS (deploy/nginx terminates TLS)
    trusted_proxies: str = ""                 # comma-separated proxy IPs allowed to set X-Forwarded-For
    rate_limit_per_minute: int = 240          # per client IP, all routes (0 disables)
    rate_limit_auth_per_minute: int = 20      # login / OTP / refresh
    rate_limit_telemetry_per_minute: int = 600  # roadside gateways post often; tune per fleet

    # --- OTP delivery ---
    # log      -> code written to server log (development only)
    # webhook  -> POST JSON to OTP_WEBHOOK_URL (generic SMS/email gateway)
    # msg91    -> MSG91 Flow API (India)        needs OTP_API_KEY + OTP_TEMPLATE_ID
    # twilio   -> Twilio Messages API           needs OTP_API_KEY ("SID:TOKEN") + OTP_SENDER_ID
    otp_provider: str = "log"
    otp_webhook_url: str = ""
    otp_api_key: str = ""
    otp_sender_id: str = ""
    otp_template_id: str = ""

    # --- OTP policy ---
    otp_ttl_seconds: int = 300
    otp_max_attempts: int = 5
    otp_resend_cooldown_seconds: int = 60
    otp_requests_per_hour: int = 5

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

    @property
    def trusted_proxy_list(self) -> tuple[str, ...]:
        return tuple(p.strip() for p in self.trusted_proxies.split(",") if p.strip())

    def production_problems(self) -> list[str]:
        """Every reason this configuration must not run as production. Empty == OK."""
        if not self.is_production:
            return []
        problems: list[str] = []
        if self.secret_key == "dev-only-change-me-in-production":
            problems.append("SECRET_KEY is the development default")
        if self.database_url.startswith("sqlite"):
            problems.append("DATABASE_URL is SQLite; production requires PostgreSQL")
        if not self.redis_url:
            problems.append("REDIS_URL unset; sessions, OTP and rate limiting need Redis")
        if any(o.startswith("http://") and "localhost" not in o and "127.0.0.1" not in o
               for o in self.cors_origin_list):
            problems.append("CORS_ORIGINS contains a plaintext http:// origin")
        if self.otp_provider == "log":
            problems.append("OTP_PROVIDER=log would write one-time codes to logs")
        if self.otp_provider != "log" and self.otp_provider != "webhook" and not self.otp_api_key:
            problems.append(f"OTP_PROVIDER={self.otp_provider} requires OTP_API_KEY")
        if self.otp_provider == "webhook" and not self.otp_webhook_url.startswith("https://"):
            problems.append("OTP_WEBHOOK_URL must be https:// in production")
        if self.rate_limit_per_minute <= 0:
            problems.append("RATE_LIMIT_PER_MINUTE is disabled")
        if self.seed_demo_data:
            problems.append("Production requires SEED_DEMO_DATA=false")
        if self.otp_provider not in {"log", "webhook", "msg91", "twilio"}:
            problems.append("Unknown OTP_PROVIDER")
        if self.otp_provider == "twilio" and (":" not in self.otp_api_key or not self.otp_sender_id):
            problems.append("Twilio requires account credentials and a provider-approved OTP_SENDER_ID")
        if self.otp_provider == "msg91" and not self.otp_template_id:
            problems.append("MSG91 requires OTP_TEMPLATE_ID")
        if not self.seed_demo_data and not (self.bootstrap_admin_email and self.bootstrap_admin_password):
            problems.append("No demo data and no BOOTSTRAP_ADMIN_EMAIL/BOOTSTRAP_ADMIN_PASSWORD — nobody could log in")
        return problems

    def validate_production(self) -> None:
        problems = self.production_problems()
        if problems:
            raise RuntimeError("Refusing to start with ENVIRONMENT=production:\n  - "
                               + "\n  - ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()
