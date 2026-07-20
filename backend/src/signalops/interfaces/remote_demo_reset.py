from __future__ import annotations

import asyncio
import hmac
from time import perf_counter
from urllib.parse import urlparse

import structlog
from sqlalchemy import delete, select

from signalops.domain.semantic import SemanticEntityType
from signalops.infrastructure.database.models import OrganizationModel, UserModel
from signalops.infrastructure.database.session import close_database, session_factory
from signalops.infrastructure.logging import configure_logging
from signalops.infrastructure.qdrant import QdrantVectorStore
from signalops.infrastructure.settings import get_settings
from signalops.interfaces.demo_verify import verify
from signalops.interfaces.reindex import queue
from signalops.interfaces.seed import seed
from signalops.interfaces.worker_drain import drain

RESET_GUARD = "incidentloom-public-demo-v1"
DEMO_ORGANIZATION_SLUG = "incidentloom-demo"


def validate_reset_guards() -> None:
    settings = get_settings()
    database = urlparse(settings.database_url.replace("postgresql+asyncpg", "postgresql", 1))
    supplied = (
        settings.demo_reset_authorization.get_secret_value()
        if settings.demo_reset_authorization
        else ""
    )
    expected = settings.demo_reset_secret.get_secret_value() if settings.demo_reset_secret else ""
    if not settings.demo_mode or settings.environment not in {"demo", "production"}:
        raise RuntimeError("Remote reset requires the guarded demo environment")
    if settings.demo_user_role != "responder":
        raise RuntimeError("Remote reset refuses a non-responder demo identity")
    if settings.demo_reset_guard != RESET_GUARD:
        raise RuntimeError("Remote reset database guard is missing or unrecognized")
    if not expected or not supplied or not hmac.compare_digest(expected, supplied):
        raise RuntimeError("Remote reset scheduler authorization failed")
    if (
        not settings.demo_database_name
        or database.path.removeprefix("/") != settings.demo_database_name
    ):
        raise RuntimeError("Remote reset database identity does not match DATABASE_URL")
    if database.hostname in {None, "localhost", "127.0.0.1", "postgres"}:
        raise RuntimeError("Remote reset refuses a local or Compose database")


async def reset() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = structlog.get_logger()
    started = perf_counter()
    validate_reset_guards()
    logger.info("remote_demo_reset_started", environment=settings.environment)
    try:
        async with session_factory() as session:
            organization = await session.scalar(
                select(OrganizationModel).where(OrganizationModel.slug == DEMO_ORGANIZATION_SLUG)
            )
            user = await session.scalar(
                select(UserModel).where(UserModel.email == settings.demo_user_email)
            )
            if organization is None or user is None:
                raise RuntimeError(
                    "Recognized demo workspace and responder must exist before reset"
                )
            vectors = QdrantVectorStore(
                str(settings.qdrant_url),
                settings.embedding_dimensions,
                settings.semantic_qdrant_timeout_seconds,
                api_key=(
                    settings.qdrant_api_key.get_secret_value() if settings.qdrant_api_key else None
                ),
            )
            try:
                await vectors.delete_organization(organization.id)
            finally:
                await vectors.aclose()
            await session.execute(
                delete(OrganizationModel).where(OrganizationModel.id == organization.id)
            )
            await session.flush()
            await session.execute(delete(UserModel).where(UserModel.id == user.id))
            await session.commit()
        await seed()
        await queue(list(SemanticEntityType))
        await drain()
        await verify()
        logger.info(
            "remote_demo_reset_completed",
            duration_ms=round((perf_counter() - started) * 1000, 2),
        )
    except Exception:
        logger.exception(
            "remote_demo_reset_failed",
            duration_ms=round((perf_counter() - started) * 1000, 2),
        )
        raise
    finally:
        await close_database()


if __name__ == "__main__":
    asyncio.run(reset())
