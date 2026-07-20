from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID


class AIGenerationKind(StrEnum):
    INCIDENT_BRIEFING = "incident_briefing"


class AIGenerationStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class AICitationSourceType(StrEnum):
    INCIDENT = "incident"
    TIMELINE_EVENT = "timeline_event"
    EVIDENCE = "evidence"
    RUNBOOK = "runbook"
    RELATED_INCIDENT = "related_incident"
    SERVICE = "service"


@dataclass(frozen=True, slots=True)
class AISource:
    source_type: AICitationSourceType
    source_id: UUID
    citation_label: str
    excerpt: str
    entity_url: str
    relevance_score: float | None = None


@dataclass(frozen=True, slots=True)
class AIBriefingContext:
    incident_id: UUID
    incident: dict[str, Any]
    sources: list[AISource]
    retrieval_metadata: dict[str, Any]


@dataclass(frozen=True, slots=True)
class AIProviderResult:
    content: dict[str, Any]
    warnings: list[str]
    cited_source_ids: list[UUID]
    input_token_count: int | None = None
    output_token_count: int | None = None


@dataclass(frozen=True, slots=True)
class AICitation:
    id: UUID
    source_type: AICitationSourceType
    source_id: UUID
    citation_label: str
    excerpt: str
    relevance_score: float | None
    entity_url: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class AIGeneration:
    id: UUID
    organization_id: UUID
    incident_id: UUID
    requested_by_user_id: UUID
    kind: AIGenerationKind
    status: AIGenerationStatus
    prompt_version: str
    provider: str
    model: str
    input_token_count: int | None
    output_token_count: int | None
    latency_ms: int | None
    draft_content: dict[str, Any] | None
    warnings: list[str]
    error_message: str | None
    citations: list[AICitation]
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


@dataclass(frozen=True, slots=True)
class IncidentArtifact:
    id: UUID
    incident_id: UUID
    artifact_type: str
    title: str
    content: dict[str, Any]
    accepted_generation_id: UUID | None
    accepted_by_user_id: UUID
    created_at: datetime
    updated_at: datetime
    version: int
    accepted_by_display_name: str | None = None


class AINotFoundError(Exception):
    """An AI generation or incident is not visible to the organization."""


class AIConflictError(Exception):
    """An AI generation lifecycle operation conflicts with current state."""


class AIProviderUnavailableError(Exception):
    """The configured AI provider cannot generate a briefing."""
