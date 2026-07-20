from __future__ import annotations

import argparse
import asyncio

import structlog

from signalops.domain.semantic import SemanticEntityType
from signalops.infrastructure.database.session import close_database, session_factory
from signalops.infrastructure.logging import configure_logging
from signalops.infrastructure.repositories.semantic import SqlAlchemySemanticRepository
from signalops.infrastructure.settings import get_settings


async def queue(entity_types: list[SemanticEntityType]) -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = structlog.get_logger()
    counts: dict[str, int] = {}
    try:
        async with session_factory() as session:
            repository = SqlAlchemySemanticRepository(session)
            for entity_type in entity_types:
                identities = await repository.list_entity_ids(entity_type)
                for organization_id, entity_id in identities:
                    await repository.queue_reindex(
                        organization_id,
                        entity_type,
                        entity_id,
                        settings.embedding_version,
                    )
                counts[entity_type.value] = len(identities)
            await session.commit()
        logger.info("semantic_reindex_queued", counts=counts)
    finally:
        await close_database()


def parse_args() -> list[SemanticEntityType]:
    parser = argparse.ArgumentParser(description="Queue semantic projection rebuilds")
    parser.add_argument(
        "entity_type",
        nargs="?",
        default="all",
        choices=["all", *(item.value for item in SemanticEntityType)],
    )
    value = parser.parse_args().entity_type
    return list(SemanticEntityType) if value == "all" else [SemanticEntityType(value)]


if __name__ == "__main__":
    asyncio.run(queue(parse_args()))
