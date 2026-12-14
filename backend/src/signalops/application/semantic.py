from __future__ import annotations

import hashlib
import re
from uuid import UUID

import structlog

from signalops.application.authentication import AuthenticationService
from signalops.application.semantic_ports import (
    EmbeddingProvider,
    SemanticRepository,
    SemanticVectorStore,
)
from signalops.domain.identity import Capability, Principal
from signalops.domain.semantic import (
    SemanticEntityType,
    SemanticIndexConflictError,
    SemanticIndexNotFoundError,
    SemanticIndexRecord,
    SemanticIndexStatus,
    SemanticIndexSummary,
)


class SemanticIndexingService:
    def __init__(
        self,
        repository: SemanticRepository,
        embeddings: EmbeddingProvider,
        vector_store: SemanticVectorStore,
        *,
        chunk_characters: int,
    ) -> None:
        self._repository = repository
        self._embeddings = embeddings
        self._vector_store = vector_store
        self._chunk_characters = chunk_characters

    async def index(
        self,
        organization_id: UUID,
        entity_type: SemanticEntityType,
        entity_id: UUID,
        *,
        force: bool = False,
    ) -> bool:
        document = await self._repository.load_document(organization_id, entity_type, entity_id)
        if document is None:
            raise SemanticIndexNotFoundError("Authoritative entity not found")
        normalized = self._normalize(document.text)
        content_hash = hashlib.sha256(normalized.encode()).hexdigest()
        current = await self._repository.get_record(organization_id, entity_type, entity_id)
        if (
            not force
            and current
            and current.status == SemanticIndexStatus.INDEXED
            and current.content_hash == content_hash
            and current.embedding_version == self._embeddings.version
        ):
            return False
        await self._repository.mark_indexing(document, content_hash, self._embeddings.version)
        try:
            chunks = self._chunk(normalized)
            vectors = await self._embeddings.embed_documents(chunks)
            if len(vectors) != len(chunks):
                raise RuntimeError("Embedding provider returned an unexpected vector count")
            await self._vector_store.replace_entity(
                document, chunks, vectors, self._embeddings.version
            )
            await self._repository.mark_indexed(
                organization_id, entity_type, entity_id, len(chunks)
            )
            structlog.get_logger().info(
                "semantic_index_completed",
                organization_id=str(organization_id),
                entity_type=entity_type.value,
                entity_id=str(entity_id),
                indexed_points=len(chunks),
            )
            return True
        except Exception as exc:
            await self._repository.mark_failed(
                organization_id,
                entity_type,
                entity_id,
                f"{type(exc).__name__}: {exc}",
            )
            structlog.get_logger().error(
                "semantic_index_failed",
                organization_id=str(organization_id),
                entity_type=entity_type.value,
                entity_id=str(entity_id),
                error_type=type(exc).__name__,
            )
            raise

    @staticmethod
    def _normalize(value: str) -> str:
        return re.sub(r"\s+", " ", value).strip()

    def _chunk(self, value: str) -> list[str]:
        if not value:
            return ["(empty operational record)"]
        words = value.split(" ")
        chunks: list[str] = []
        current: list[str] = []
        current_size = 0
        for word in words:
            added = len(word) + (1 if current else 0)
            if current and current_size + added > self._chunk_characters:
                chunks.append(" ".join(current))
                current, current_size = [], 0
            current.append(word)
            current_size += len(word) + (1 if current_size else 0)
        if current:
            chunks.append(" ".join(current))
        return chunks


class SemanticOperationsService:
    def __init__(self, repository: SemanticRepository) -> None:
        self._repository = repository

    @staticmethod
    def _require_admin(principal: Principal) -> None:
        AuthenticationService.require(principal, Capability.MANAGE_ORGANIZATION)

    async def status(
        self,
        principal: Principal,
        *,
        status: SemanticIndexStatus | None,
        entity_type: SemanticEntityType | None,
        offset: int,
        limit: int,
    ) -> tuple[list[SemanticIndexRecord], int, list[SemanticIndexSummary]]:
        self._require_admin(principal)
        records, total = await self._repository.list_records(
            principal.organization_id,
            status=status,
            entity_type=entity_type,
            offset=offset,
            limit=limit,
        )
        return records, total, await self._repository.summaries(principal.organization_id)

    async def retry(
        self, principal: Principal, entity_type: SemanticEntityType, entity_id: UUID
    ) -> SemanticIndexRecord:
        self._require_admin(principal)
        current = await self._repository.get_record(
            principal.organization_id, entity_type, entity_id
        )
        if current is None:
            raise SemanticIndexNotFoundError("Semantic index record not found")
        if current.status != SemanticIndexStatus.FAILED:
            raise SemanticIndexConflictError("Only failed semantic records can be retried")
        retried = await self._repository.request_retry(
            principal.organization_id, entity_type, entity_id
        )
        if retried is None:
            raise SemanticIndexConflictError("Semantic index record changed before retry")
        return retried
