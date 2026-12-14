from __future__ import annotations

from typing import Protocol
from uuid import UUID

from signalops.domain.semantic import (
    SemanticDocument,
    SemanticEntityType,
    SemanticIndexRecord,
    SemanticIndexStatus,
    SemanticIndexSummary,
)


class EmbeddingProvider(Protocol):
    @property
    def dimensions(self) -> int: ...

    @property
    def version(self) -> str: ...

    async def embed(self, texts: list[str]) -> list[list[float]]: ...

    async def embed_documents(
        self, texts: list[str], *, title: str | None = None
    ) -> list[list[float]]: ...

    async def embed_query(self, text: str) -> list[float]: ...


class EmbeddingBudgetGuard(Protocol):
    async def authorize(self, *, estimated_tokens: int, request_count: int = 1) -> None: ...


class SemanticVectorStore(Protocol):
    async def replace_entity(
        self,
        document: SemanticDocument,
        chunks: list[str],
        vectors: list[list[float]],
        embedding_version: str,
    ) -> None: ...


class SemanticRepository(Protocol):
    async def load_document(
        self, organization_id: UUID, entity_type: SemanticEntityType, entity_id: UUID
    ) -> SemanticDocument | None: ...

    async def list_entity_ids(self, entity_type: SemanticEntityType) -> list[tuple[UUID, UUID]]: ...

    async def get_record(
        self, organization_id: UUID, entity_type: SemanticEntityType, entity_id: UUID
    ) -> SemanticIndexRecord | None: ...

    async def mark_indexing(
        self,
        document: SemanticDocument,
        content_hash: str,
        embedding_version: str,
    ) -> SemanticIndexRecord: ...

    async def mark_indexed(
        self,
        organization_id: UUID,
        entity_type: SemanticEntityType,
        entity_id: UUID,
        indexed_points: int,
    ) -> SemanticIndexRecord: ...

    async def mark_failed(
        self,
        organization_id: UUID,
        entity_type: SemanticEntityType,
        entity_id: UUID,
        error: str,
    ) -> SemanticIndexRecord: ...

    async def list_records(
        self,
        organization_id: UUID,
        *,
        status: SemanticIndexStatus | None,
        entity_type: SemanticEntityType | None,
        offset: int,
        limit: int,
    ) -> tuple[list[SemanticIndexRecord], int]: ...

    async def summaries(self, organization_id: UUID) -> list[SemanticIndexSummary]: ...

    async def request_retry(
        self, organization_id: UUID, entity_type: SemanticEntityType, entity_id: UUID
    ) -> SemanticIndexRecord | None: ...
