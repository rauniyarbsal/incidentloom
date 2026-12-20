from __future__ import annotations

import asyncio
import signal
from datetime import timedelta
from typing import cast

import structlog
from redis.asyncio import Redis

from signalops.application.ai import AIService
from signalops.application.outbox_worker import OutboxProcessor, audit_logging_handler
from signalops.application.semantic import SemanticIndexingService
from signalops.application.semantic_ports import EmbeddingProvider
from signalops.domain.outbox import OutboxEvent, OutboxEventType
from signalops.domain.semantic import SemanticEntityType
from signalops.infrastructure.ai_providers import OpenAICompatibleProvider, create_ai_provider
from signalops.infrastructure.ai_retrieval import SemanticAIRetriever
from signalops.infrastructure.database.session import close_database, session_factory
from signalops.infrastructure.embeddings import (
    GeminiEmbeddingProvider,
    OpenAIEmbeddingProvider,
    create_embedding_provider,
)
from signalops.infrastructure.logging import configure_logging
from signalops.infrastructure.qdrant import QdrantVectorStore
from signalops.infrastructure.repositories.ai import SqlAlchemyAIRepository
from signalops.infrastructure.repositories.outbox import SqlAlchemyOutboxRepository
from signalops.infrastructure.repositories.search import SqlAlchemySearchRepository
from signalops.infrastructure.repositories.semantic import SqlAlchemySemanticRepository
from signalops.infrastructure.settings import Settings, get_settings


class WorkerRuntime:
    def __init__(
        self,
        settings: Settings,
        *,
        redis: Redis | None = None,
        poll_interval_seconds: float | None = None,
        batch_size: int | None = None,
        close_db_on_exit: bool = True,
    ) -> None:
        self._settings = settings
        self._poll_interval_seconds = (
            poll_interval_seconds
            if poll_interval_seconds is not None
            else settings.outbox_poll_interval_seconds
        )
        self._batch_size = batch_size if batch_size is not None else settings.outbox_batch_size
        self._close_db_on_exit = close_db_on_exit
        self._stop = asyncio.Event()
        self._last_poll_failed = False
        self._logger = structlog.get_logger()
        self._owns_redis = redis is None and (
            settings.embedding_provider == "gemini" or settings.ai_provider == "openai"
        )
        self._redis: Redis | None = (
            redis
            if redis is not None
            else (
                cast(Redis, Redis.from_url(settings.redis_url, decode_responses=True))
                if (settings.embedding_provider == "gemini" or settings.ai_provider == "openai")
                else None
            )
        )

    async def run(self) -> None:
        registered = [event_type.value for event_type in OutboxEventType]
        self._logger.info(
            "worker_started",
            registered_events=registered,
            poll_interval_seconds=self._poll_interval_seconds,
            batch_size=self._batch_size,
            in_process=not self._close_db_on_exit,
        )
        consecutive_failures = 0
        try:
            while not self._stop.is_set():
                processed = await self._poll_once()
                if self._last_poll_failed:
                    consecutive_failures += 1
                    delay = min(
                        60.0,
                        self._poll_interval_seconds * (2 ** min(consecutive_failures - 1, 4)),
                    )
                    await self._wait_stop(delay)
                    continue
                consecutive_failures = 0
                if processed == 0:
                    await self._wait_stop(self._poll_interval_seconds)
        finally:
            await self.aclose()
            if self._close_db_on_exit:
                await close_database()
            self._logger.info("worker_stopped", in_process=not self._close_db_on_exit)

    async def _wait_stop(self, delay_seconds: float) -> None:
        try:
            await asyncio.wait_for(self._stop.wait(), timeout=delay_seconds)
        except TimeoutError:
            pass

    async def aclose(self) -> None:
        if self._owns_redis and self._redis is not None:
            await self._redis.aclose()
            self._redis = None

    async def _poll_once(self) -> int:
        vector_store: QdrantVectorStore | None = None
        embeddings: EmbeddingProvider | None = None
        ai_provider = None
        semantic: SemanticIndexingService | None = None
        ai_service: AIService | None = None
        self._last_poll_failed = False
        try:
            async with session_factory() as session:
                repository = SqlAlchemyOutboxRepository(session)
                stale_after_seconds = max(
                    float(self._settings.outbox_lease_seconds),
                    float(self._settings.ai_timeout_seconds) * 2.0
                    + float(self._settings.embedding_timeout_seconds) * 2.0
                    + float(self._settings.semantic_qdrant_timeout_seconds)
                    + 15.0,
                )

                def ensure_services() -> tuple[SemanticIndexingService, AIService]:
                    nonlocal vector_store, embeddings, ai_provider, semantic, ai_service
                    if semantic is not None and ai_service is not None:
                        return semantic, ai_service
                    embeddings = create_embedding_provider(
                        self._settings, redis=self._redis, max_retries=1
                    )
                    vector_store = QdrantVectorStore(
                        str(self._settings.qdrant_url),
                        embeddings.dimensions,
                        self._settings.semantic_qdrant_timeout_seconds,
                        api_key=self._settings.qdrant_api_key.get_secret_value()
                        if self._settings.qdrant_api_key
                        else None,
                        embedding_version=embeddings.version,
                    )
                    semantic = SemanticIndexingService(
                        SqlAlchemySemanticRepository(session),
                        embeddings,
                        vector_store,
                        chunk_characters=self._settings.semantic_chunk_characters,
                    )
                    ai_provider = create_ai_provider(
                        self._settings, redis=self._redis, max_retries=1
                    )
                    ai_service = AIService(
                        SqlAlchemyAIRepository(session),
                        ai_provider,
                        prompt_version=self._settings.ai_prompt_version,
                        retriever=SemanticAIRetriever(
                            embeddings, vector_store, SqlAlchemySearchRepository(session)
                        ),
                        stale_running_after_seconds=stale_after_seconds,
                    )
                    return semantic, ai_service

                async def handler(event: OutboxEvent) -> None:
                    await audit_logging_handler(event)
                    entity_type = _semantic_entity_type(event.event_type)
                    if (
                        entity_type
                        or event.event_type == OutboxEventType.AI_BRIEFING_REQUESTED.value
                    ):
                        batch_semantic, batch_ai = ensure_services()
                        if entity_type:
                            await batch_semantic.index(
                                event.organization_id,
                                entity_type,
                                event.aggregate_id,
                                force=bool(event.payload.get("semanticReindex")),
                            )
                        if event.event_type == OutboxEventType.AI_BRIEFING_REQUESTED.value:
                            await batch_ai.process_generation(
                                event.organization_id, event.aggregate_id
                            )

                processor = OutboxProcessor(
                    repository,
                    {event_type.value: handler for event_type in OutboxEventType},
                    batch_size=self._batch_size,
                    lease_timeout=timedelta(seconds=stale_after_seconds),
                    base_backoff_seconds=self._settings.outbox_base_backoff_seconds,
                    should_stop=self._stop.is_set,
                )
                return await processor.process_batch()
        except Exception as exc:
            self._last_poll_failed = True
            self._logger.exception("worker_poll_failed", error=str(exc))
            return 0
        finally:
            if vector_store:
                await vector_store.aclose()
            if isinstance(embeddings, OpenAIEmbeddingProvider | GeminiEmbeddingProvider):
                await embeddings.aclose()
            if isinstance(ai_provider, OpenAICompatibleProvider):
                await ai_provider.aclose()

    def stop(self) -> None:
        self._stop.set()


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    runtime = WorkerRuntime(settings)
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, runtime.stop)
    await runtime.run()


def _semantic_entity_type(event_type: str) -> SemanticEntityType | None:
    return {
        OutboxEventType.RUNBOOK_CREATED.value: SemanticEntityType.RUNBOOK,
        OutboxEventType.RUNBOOK_UPDATED.value: SemanticEntityType.RUNBOOK,
        OutboxEventType.EVIDENCE_CREATED.value: SemanticEntityType.EVIDENCE,
        OutboxEventType.TIMELINE_EVENT_CREATED.value: SemanticEntityType.TIMELINE,
        OutboxEventType.INCIDENT_CREATED.value: SemanticEntityType.INCIDENT,
        OutboxEventType.INCIDENT_UPDATED.value: SemanticEntityType.INCIDENT,
        OutboxEventType.INCIDENT_TRANSITIONED.value: SemanticEntityType.INCIDENT,
        OutboxEventType.SERVICE_CREATED.value: SemanticEntityType.SERVICE,
        OutboxEventType.SERVICE_UPDATED.value: SemanticEntityType.SERVICE,
    }.get(event_type)


if __name__ == "__main__":
    asyncio.run(main())
