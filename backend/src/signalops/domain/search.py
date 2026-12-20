from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class SearchResultType(StrEnum):
    INCIDENT = "incident"
    SERVICE = "service"
    RUNBOOK = "runbook"
    EVIDENCE = "evidence"
    TIMELINE_EVENT = "timeline_event"


class SearchMode(StrEnum):
    KEYWORD = "keyword"
    SEMANTIC = "semantic"


class RetrievalMode(StrEnum):
    KEYWORD = "keyword"
    SEMANTIC = "semantic"
    KEYWORD_FALLBACK = "keyword_fallback"


@dataclass(frozen=True, slots=True)
class SemanticSearchCandidate:
    entity_id: UUID
    type: SearchResultType
    score: float


@dataclass(frozen=True, slots=True)
class SearchResult:
    id: UUID
    type: SearchResultType
    title: str
    excerpt: str
    matched_field: str
    entity_url: str
    related_incident_id: UUID | None
    related_service_id: UUID | None
    occurred_at: datetime | None
    updated_at: datetime | None
    score: float
    retrieval_mode: RetrievalMode = RetrievalMode.KEYWORD
    source_entity_id: UUID | None = None
    citation_label: str | None = None
    related_incident_reference: str | None = None


class InvalidSearchError(Exception):
    """The requested search has no searchable query or filters."""


class SemanticRetrievalUnavailableError(Exception):
    """The semantic projection or embedding provider is unavailable."""


class SemanticSearchQuotaExceededError(SemanticRetrievalUnavailableError):
    """The caller or provider semantic search quota was exceeded."""

    def __init__(self, message: str, *, retry_after_seconds: float | None = None) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds
