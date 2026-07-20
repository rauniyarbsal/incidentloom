from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from signalops.domain.semantic import (
    SemanticIndexRecord,
    SemanticIndexStatus,
    SemanticIndexSummary,
)


class SemanticIndexRecordResponse(BaseModel):
    id: UUID
    entity_type: str = Field(serialization_alias="entityType")
    entity_id: UUID = Field(serialization_alias="entityId")
    status: SemanticIndexStatus
    content_hash: str | None = Field(serialization_alias="contentHash")
    embedding_version: str = Field(serialization_alias="embeddingVersion")
    indexed_points: int = Field(serialization_alias="indexedPoints")
    last_indexed_at: datetime | None = Field(serialization_alias="lastIndexedAt")
    last_error: str | None = Field(serialization_alias="lastError")
    updated_at: datetime = Field(serialization_alias="updatedAt")

    @classmethod
    def from_domain(cls, record: SemanticIndexRecord) -> SemanticIndexRecordResponse:
        return cls(
            id=record.id,
            entity_type=record.entity_type.value,
            entity_id=record.entity_id,
            status=record.status,
            content_hash=record.content_hash,
            embedding_version=record.embedding_version,
            indexed_points=record.indexed_points,
            last_indexed_at=record.last_indexed_at,
            last_error=record.last_error,
            updated_at=record.updated_at,
        )


class SemanticIndexSummaryResponse(BaseModel):
    entity_type: str = Field(serialization_alias="entityType")
    total: int
    indexed: int
    pending: int
    failed: int

    @classmethod
    def from_domain(cls, summary: SemanticIndexSummary) -> SemanticIndexSummaryResponse:
        return cls(
            entity_type=summary.entity_type.value,
            total=summary.total,
            indexed=summary.indexed,
            pending=summary.pending,
            failed=summary.failed,
        )


class SemanticIndexStatusResponse(BaseModel):
    items: list[SemanticIndexRecordResponse]
    summaries: list[SemanticIndexSummaryResponse]
    rebuild_status: str = Field(serialization_alias="rebuildStatus")
    total: int
    offset: int
    limit: int
