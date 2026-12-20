from __future__ import annotations

import asyncio
from collections.abc import Callable
from urllib.parse import urlparse

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from signalops.infrastructure.logging import configure_logging
from signalops.infrastructure.settings import get_settings


async def _has_active_generation_guard(database_url: str) -> bool:
    engine = create_async_engine(database_url)
    try:
        async with engine.connect() as conn:
            is_valid = await conn.scalar(
                text(
                    """
                    SELECT
                        idx.indisunique
                        AND idx.indisvalid
                        AND idx.indisready
                        AND tbl.relname = 'ai_generations'
                        AND pg_get_indexdef(cls.oid) ILIKE '%(organization_id, incident_id)%'
                        AND pg_get_expr(idx.indpred, idx.indrelid) ILIKE '%queued%'
                        AND pg_get_expr(idx.indpred, idx.indrelid) ILIKE '%running%'
                    FROM pg_class AS cls
                    JOIN pg_namespace AS ns ON ns.oid = cls.relnamespace
                    JOIN pg_index AS idx ON idx.indexrelid = cls.oid
                    JOIN pg_class AS tbl ON tbl.oid = idx.indrelid
                    WHERE ns.nspname = current_schema()
                      AND cls.relname = 'uq_ai_generations_active_incident'
                    """
                )
            )
            return bool(is_valid)
    finally:
        await engine.dispose()


def _check_active_generation_guard(database_url: str) -> bool:
    return asyncio.run(_has_active_generation_guard(database_url))


def check(*, db_guard_checker: Callable[[str], bool] | None = None) -> None:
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
    if settings.ai_provider == "openai":
        if (
            not settings.ai_openai_api_key
            or not settings.ai_openai_api_key.get_secret_value().strip()
        ):
            problems.append("SIGNALOPS_AI_OPENAI_API_KEY is required")
        if not settings.ai_openai_base_url.lower().startswith("https://"):
            problems.append("SIGNALOPS_AI_OPENAI_BASE_URL must use HTTPS in deployed mode")
    if settings.demo_allow_ai_generation:
        if settings.ai_provider in {"deterministic", "disabled"}:
            problems.append("Enabled demo AI generation requires an external AI provider")
        if settings.rate_limit_ai > 10 or settings.rate_limit_ai_daily > 100:
            problems.append("Demo AI generation principal limits exceed safe free-tier bounds")
        if (
            "groq.com" in settings.ai_openai_base_url.lower()
            and settings.ai_openai_tpm_limit > 8_000
        ):
            problems.append("SIGNALOPS_AI_OPENAI_TPM_LIMIT must stay within 8000 TPM for Groq")
        checker = db_guard_checker or _check_active_generation_guard
        try:
            has_guard = checker(settings.database_url)
        except Exception as exc:
            structlog.get_logger().warning(
                "deploy_check_db_guard_failed", error_type=type(exc).__name__
            )
            has_guard = False
        if not has_guard:
            problems.append(
                "PostgreSQL unique index uq_ai_generations_active_incident (migration 0010) "
                "is required before enabling live AI generation"
            )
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
        in_process_worker_enabled=settings.in_process_worker_enabled,
    )


if __name__ == "__main__":
    check()
