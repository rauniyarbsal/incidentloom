from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from signalops.domain.ai import DEFAULT_BRIEFING_PROMPT_VERSION


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SIGNALOPS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    product_name: str = "IncidentLoom"
    product_short_name: str = "IncidentLoom"
    product_tagline: str = "Evidence-grounded incident investigation and operational memory."
    product_description: str = (
        "IncidentLoom is an AI-assisted incident intelligence platform that helps "
        "engineering teams reconstruct incidents, organize evidence, retrieve relevant "
        "operational knowledge, and create cited, human-reviewed investigation briefings."
    )
    application_name: str = "IncidentLoom API"
    environment: Literal["development", "test", "staging", "demo", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    database_url: str = "postgresql+asyncpg://signalops:signalops@postgres:5432/signalops"
    redis_url: str = "redis://redis:6379/0"
    qdrant_url: AnyHttpUrl = AnyHttpUrl("http://qdrant:6333")
    qdrant_api_key: SecretStr | None = None
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    dependency_timeout_seconds: float = Field(default=2.0, gt=0, le=10)
    access_token_secret: str = Field(
        default="local-development-secret-change-before-production",
        min_length=32,
    )
    access_token_minutes: int = Field(default=10, ge=1, le=60)
    refresh_token_days: int = Field(default=14, ge=1, le=90)
    token_issuer: str = "signalops-api"
    refresh_cookie_name: str = "signalops_refresh"
    csrf_cookie_name: str = "signalops_csrf"
    cookie_secure: bool = False
    cookie_domain: str | None = None
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    max_request_body_bytes: int = Field(default=131_072, ge=16_384, le=1_048_576)
    demo_mode: bool = False
    demo_user_email: str = "demo@incidentloom.app"
    demo_user_role: Literal["viewer", "responder", "admin"] = "responder"
    demo_user_password: SecretStr | None = None
    demo_allow_ai_generation: bool = False
    demo_reset_secret: SecretStr | None = None
    demo_reset_authorization: SecretStr | None = None
    demo_reset_guard: str | None = None
    demo_database_name: str | None = None
    deployed_api_url: AnyHttpUrl | None = None
    deployed_frontend_url: AnyHttpUrl | None = None
    public_signup_enabled: bool = False
    rate_limit_login_failures: int = Field(default=8, ge=1, le=100)
    rate_limit_mutations: int = Field(default=30, ge=1, le=500)
    rate_limit_search: int = Field(default=120, ge=1, le=1000)
    rate_limit_semantic_search: int = Field(default=15, ge=1, le=1000)
    rate_limit_semantic_search_daily: int = Field(default=200, ge=1, le=100_000)
    rate_limit_ai: int = Field(default=3, ge=1, le=50)
    rate_limit_ai_daily: int = Field(default=25, ge=1, le=10_000)
    rate_limit_window_seconds: int = Field(default=60, ge=10, le=3600)
    outbox_poll_interval_seconds: float = Field(default=1.0, ge=0.1, le=60)
    outbox_batch_size: int = Field(default=25, ge=1, le=500)
    outbox_max_attempts: int = Field(default=5, ge=1, le=20)
    outbox_lease_seconds: int = Field(default=60, ge=5, le=3600)
    outbox_base_backoff_seconds: float = Field(default=2.0, ge=0.1, le=300)
    in_process_worker_enabled: bool = False
    in_process_worker_poll_interval_seconds: float = Field(default=5.0, ge=0.5, le=60)
    in_process_worker_batch_size: int = Field(default=5, ge=1, le=100)
    in_process_worker_shutdown_timeout_seconds: float = Field(default=10.0, ge=1.0, le=60)
    embedding_provider: Literal["deterministic", "openai", "gemini"] = "deterministic"
    embedding_version: str = "deterministic-v1"
    embedding_dimensions: int = Field(default=256, ge=8, le=4096)
    embedding_openai_api_key: SecretStr | None = None
    embedding_openai_model: str = "text-embedding-3-small"
    embedding_openai_base_url: str = "https://api.openai.com/v1"
    embedding_gemini_api_key: SecretStr | None = None
    embedding_gemini_model: str = "gemini-embedding-2"
    embedding_gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    embedding_timeout_seconds: float = Field(default=15.0, gt=0, le=60)
    embedding_gemini_max_batch_size: int = Field(default=25, ge=1, le=100)
    embedding_gemini_max_input_chars: int = Field(default=16_000, ge=500, le=64_000)
    embedding_gemini_max_concurrency: int = Field(default=4, ge=1, le=20)
    embedding_gemini_rpm_limit: int = Field(default=60, ge=1, le=1000)
    embedding_gemini_tpm_limit: int = Field(default=24_000, ge=1000, le=1_000_000)
    embedding_gemini_rpd_limit: int = Field(default=800, ge=1, le=100_000)
    semantic_chunk_characters: int = Field(default=1800, ge=200, le=12000)
    semantic_qdrant_timeout_seconds: float = Field(default=10, ge=0.5, le=60)
    ai_provider: Literal["disabled", "deterministic", "openai"] = "deterministic"
    ai_prompt_version: str = DEFAULT_BRIEFING_PROMPT_VERSION
    ai_openai_api_key: SecretStr | None = None
    ai_openai_model: str = "gpt-4.1-mini"
    ai_openai_base_url: str = "https://api.openai.com/v1"
    ai_timeout_seconds: float = Field(default=45, ge=1, le=180)
    ai_openai_max_completion_tokens: int = Field(default=1400, ge=256, le=8192)
    ai_openai_max_context_chars: int = Field(default=12_000, ge=2000, le=64_000)
    ai_openai_reasoning_effort: Literal["low", "medium", "high"] | None = "low"
    ai_openai_rpm_limit: int = Field(default=20, ge=1, le=10_000)
    ai_openai_tpm_limit: int = Field(default=6_400, ge=1_000, le=1_000_000)
    ai_openai_rpd_limit: int = Field(default=500, ge=1, le=100_000)
    ai_openai_max_concurrency: int = Field(default=2, ge=1, le=20)

    @field_validator(
        "cookie_domain",
        "demo_reset_guard",
        "demo_database_name",
        "deployed_api_url",
        "deployed_frontend_url",
        "embedding_openai_api_key",
        "embedding_gemini_api_key",
        "ai_openai_api_key",
        mode="before",
    )
    @classmethod
    def empty_string_is_unset(cls, value: object) -> object:
        return None if value == "" else value

    @model_validator(mode="after")
    def validate_production_security(self) -> Settings:
        deployed = self.environment in {"demo", "production"} or self.demo_mode
        if "*" in self.cors_origins:
            raise ValueError("Wildcard CORS is incompatible with credentialed requests")
        if deployed:
            if self.access_token_secret.startswith("local-development"):
                raise ValueError("A deployed access token secret must be configured")
            if not self.cookie_secure:
                raise ValueError("Secure cookies are required in demo/production")
            if self.cookie_samesite != "none":
                raise ValueError("Cross-domain demo/production cookies require SameSite=None")
            for origin in self.cors_origins:
                lowered = origin.lower()
                if "localhost" in lowered or "127.0.0.1" in lowered:
                    raise ValueError("Localhost CORS origins are not allowed in demo/production")
                if not lowered.startswith("https://"):
                    raise ValueError("HTTPS CORS origins are required in demo/production")
        if self.environment == "production":
            if self.embedding_provider == "deterministic":
                raise ValueError("A production embedding provider must be configured")
            if self.ai_provider == "deterministic":
                raise ValueError("A production AI provider must be configured")
        if self.demo_mode:
            if self.environment not in {"demo", "production"}:
                raise ValueError("DEMO_MODE requires the demo or production environment")
            if self.demo_user_role == "admin":
                raise ValueError("The public demo user must never be an admin")
            if self.public_signup_enabled:
                raise ValueError("Public signup must remain disabled for the demo")
            if not self.demo_user_password or len(self.demo_user_password.get_secret_value()) < 12:
                raise ValueError("The demo user password must contain at least 12 characters")
            if self.demo_allow_ai_generation and self.ai_provider != "openai":
                raise ValueError(
                    "Enabled demo AI generation requires an external AI provider (openai)"
                )
        if self.embedding_provider == "openai" and (
            not self.embedding_openai_api_key
            or not self.embedding_openai_api_key.get_secret_value().strip()
        ):
            raise ValueError("SIGNALOPS_EMBEDDING_OPENAI_API_KEY is required")
        if self.embedding_provider == "gemini":
            if (
                not self.embedding_gemini_api_key
                or not self.embedding_gemini_api_key.get_secret_value().strip()
            ):
                raise ValueError("SIGNALOPS_EMBEDDING_GEMINI_API_KEY is required")
            if not self.embedding_gemini_model.strip():
                raise ValueError("SIGNALOPS_EMBEDDING_GEMINI_MODEL is required")
            if not (128 <= self.embedding_dimensions <= 3072):
                raise ValueError("Gemini embedding dimensions must be between 128 and 3072")
            normalized_model = self.embedding_gemini_model.strip().removeprefix("models/").lower()
            if (
                self.embedding_version == "deterministic-v1"
                or self.embedding_version.startswith("openai-")
                or normalized_model not in self.embedding_version.lower()
            ):
                raise ValueError(
                    "SIGNALOPS_EMBEDDING_VERSION must identify the active Gemini model "
                    "and dimensions"
                )
        if self.ai_provider == "openai":
            if not self.ai_openai_api_key or not self.ai_openai_api_key.get_secret_value().strip():
                raise ValueError("SIGNALOPS_AI_OPENAI_API_KEY is required")
            if not self.ai_openai_model.strip():
                raise ValueError("SIGNALOPS_AI_OPENAI_MODEL is required")
            if not self.ai_openai_base_url.strip():
                raise ValueError("SIGNALOPS_AI_OPENAI_BASE_URL is required")
            if self.ai_prompt_version.strip() != DEFAULT_BRIEFING_PROMPT_VERSION:
                raise ValueError(
                    "SIGNALOPS_AI_PROMPT_VERSION must match active OpenAI briefing "
                    f"instructions ({DEFAULT_BRIEFING_PROMPT_VERSION})"
                )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
