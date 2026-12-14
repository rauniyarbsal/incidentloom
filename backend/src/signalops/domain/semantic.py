from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID


class SemanticEntityType(StrEnum):
    RUNBOOK = "runbook"
    EVIDENCE = "evidence"
    TIMELINE = "timeline"
    INCIDENT = "incident"
    SERVICE = "service"

    @property
    def collection(self) -> str:
        return {
            self.RUNBOOK: "runbooks",
            self.EVIDENCE: "evidence",
            self.TIMELINE: "timeline",
            self.INCIDENT: "incidents",
            self.SERVICE: "services",
        }[self]


class SemanticIndexStatus(StrEnum):
    PENDING = "pending"
    INDEXING = "indexing"
    INDEXED = "indexed"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class SemanticDocument:
    organization_id: UUID
    entity_type: SemanticEntityType
    entity_id: UUID
    text: str
    service_id: UUID | None
    incident_id: UUID | None
    metadata: dict[str, Any]


@dataclass(frozen=True, slots=True)
class SemanticIndexRecord:
    id: UUID
    organization_id: UUID
    entity_type: SemanticEntityType
    entity_id: UUID
    status: SemanticIndexStatus
    content_hash: str | None
    embedding_version: str
    indexed_points: int
    last_indexed_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class SemanticIndexSummary:
    entity_type: SemanticEntityType
    total: int
    indexed: int
    pending: int
    failed: int


class SemanticIndexNotFoundError(Exception):
    """A semantic index entity is not visible within the organization."""


class SemanticIndexConflictError(Exception):
    """A semantic index operation conflicts with current state."""


class EmbeddingProviderUnavailableError(Exception):
    """The configured embedding provider or its budget control is unavailable."""


class EmbeddingQuotaExceededError(EmbeddingProviderUnavailableError):
    """The configured embedding provider rate or quota budget was exceeded."""

    def __init__(self, message: str, *, retry_after_seconds: float | None = None) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds
