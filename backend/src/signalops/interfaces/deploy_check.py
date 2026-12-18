from __future__ import annotations

from urllib.parse import urlparse

import structlog

from signalops.infrastructure.logging import configure_logging
from signalops.infrastructure.settings import get_settings


def check() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    problems: list[str] = []
    database = urlparse(settings.database_url.replace("postgresql+asyncpg", "postgresql", 1))
    redis = urlparse(settings.redis_url)
    qdrant = urlparse(str(settings.qdrant_url))

    if not settings.demo_mode:
        problems.append("SIGNALOPS_DEMO_MODE must be true")
    if settings.environment not in {"demo", "production"}:
        problems.append("SIGNALOPS_ENVIRONMENT must be demo or production")
    if not settings.demo_user_password:
        problems.append("SIGNALOPS_DEMO_USER_PASSWORD is required")
    if settings.demo_user_role != "responder":
        problems.append("SIGNALOPS_DEMO_USER_ROLE must be responder")
    if not settings.demo_reset_secret or len(settings.demo_reset_secret.get_secret_value()) < 32:
        problems.append("SIGNALOPS_DEMO_RESET_SECRET must contain at least 32 characters")
    if settings.demo_reset_guard != "incidentloom-public-demo-v1":
        problems.append("SIGNALOPS_DEMO_RESET_GUARD is missing or unrecognized")
    if (
        not settings.demo_database_name
        or database.path.removeprefix("/") != settings.demo_database_name
    ):
        problems.append("SIGNALOPS_DEMO_DATABASE_NAME must match DATABASE_URL")
    if database.hostname in {None, "localhost", "127.0.0.1", "postgres"}:
        problems.append("DATABASE_URL must identify a managed, non-local PostgreSQL host")
    if "ssl" not in database.query.lower():
        problems.append("DATABASE_URL must explicitly enable SSL")
    if redis.scheme != "rediss":
        problems.append("SIGNALOPS_REDIS_URL must use TLS (rediss://)")
    if qdrant.scheme != "https" or qdrant.hostname in {None, "localhost", "qdrant"}:
        problems.append("SIGNALOPS_QDRANT_URL must use a managed HTTPS endpoint")
    if not settings.qdrant_api_key:
        problems.append("SIGNALOPS_QDRANT_API_KEY is required")
    if settings.embedding_provider == "deterministic":
        problems.append("A deployed embedding provider must be configured")
    if settings.embedding_provider == "gemini" and (
        not settings.embedding_gemini_api_key
        or not settings.embedding_gemini_api_key.get_secret_value().strip()
    ):
        problems.append("SIGNALOPS_EMBEDDING_GEMINI_API_KEY is required")
    if settings.embedding_provider == "openai" and (
        not settings.embedding_openai_api_key
        or not settings.embedding_openai_api_key.get_secret_value().strip()
    ):
        problems.append("SIGNALOPS_EMBEDDING_OPENAI_API_KEY is required")
    if settings.demo_allow_ai_generation and settings.ai_provider in {
        "deterministic",
        "disabled",
    }:
        problems.append("Enabled demo AI generation requires an external AI provider")
    if settings.ai_provider == "openai" and (
        not settings.ai_openai_api_key or not settings.ai_openai_api_key.get_secret_value().strip()
    ):
        problems.append("SIGNALOPS_AI_OPENAI_API_KEY is required")
    if settings.public_signup_enabled:
        problems.append("Public signup must be disabled")

    if problems:
        raise RuntimeError("Deployment configuration rejected:\n- " + "\n- ".join(problems))
    structlog.get_logger().info(
        "deploy_check_passed",
        environment=settings.environment,
        demo_mode=settings.demo_mode,
        cors_origin_count=len(settings.cors_origins),
        ai_generation_enabled=settings.demo_allow_ai_generation,
    )


if __name__ == "__main__":
    check()
