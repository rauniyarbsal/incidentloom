from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

DEFAULT_BRIEFING_PROMPT_VERSION = "incident-briefing-v2"

TEXT_BRIEFING_SECTIONS: tuple[str, ...] = (
    "executiveSummary",
    "technicalSummary",
    "currentStatus",
)

LIST_BRIEFING_SECTIONS: tuple[str, ...] = (
    "likelyContributingFactors",
    "timelineHighlights",
    "evidenceSummary",
    "relevantRunbooks",
    "relatedIncidents",
    "openQuestions",
    "suggestedNextSteps",
)

REQUIRED_BRIEFING_SECTIONS: frozenset[str] = frozenset(
    (*TEXT_BRIEFING_SECTIONS, *LIST_BRIEFING_SECTIONS)
)


def validate_briefing_content(content: dict[str, Any]) -> None:
    """Validate that required briefing sections exist with expected string or list types."""
    missing = REQUIRED_BRIEFING_SECTIONS.difference(content)
    if missing:
        missing_list = ", ".join(sorted(missing))
        raise ValueError(f"AI provider response is missing required sections: {missing_list}")
    for key in TEXT_BRIEFING_SECTIONS:
        value = content.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"AI provider response section '{key}' must be a non-empty string")
    for key in LIST_BRIEFING_SECTIONS:
        value = content.get(key)
        if not isinstance(value, list) or any(
            not isinstance(item, str) or not item.strip() for item in value
        ):
            raise ValueError(
                f"AI provider response section '{key}' must be a list of non-empty strings"
            )


def sanitize_ai_error(message: str, *, secrets: tuple[str, ...] = ()) -> str:
    """Scrub provider credentials and cap persisted or returned AI error messages."""
    cleaned = message
    for secret in secrets:
        if secret:
            cleaned = cleaned.replace(secret, "[REDACTED]")
    cleaned = re.sub(r"Bearer\s+[A-Za-z0-9._\-]+", "Bearer [REDACTED]", cleaned, flags=re.I)
    cleaned = re.sub(r"\b(?:gsk|sk)_[A-Za-z0-9._\-]{8,}\b", "[REDACTED]", cleaned)
    cleaned = re.sub(r"\bsk-[A-Za-z0-9._\-]{8,}\b", "[REDACTED]", cleaned)
    cleaned = re.sub(r"\bAIza[0-9A-Za-z\-_]{10,}\b", "[REDACTED]", cleaned)
    return " ".join(cleaned.split())[:500]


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


class AISourceOrigin(StrEnum):
    DIRECT_CONTEXT = "direct_context"
    SEMANTIC_RETRIEVAL = "semantic_retrieval"
    UNKNOWN = "unknown"


class AISourceOwnership(StrEnum):
    TARGET_INCIDENT = "target_incident"
    RELATED_INCIDENT = "related_incident"
    OTHER_INCIDENT = "other_incident"
    SHARED_KNOWLEDGE = "shared_knowledge"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class AISource:
    source_type: AICitationSourceType
    source_id: UUID
    citation_label: str
    excerpt: str
    entity_url: str
    relevance_score: float | None = None
    retrieval_origin: AISourceOrigin = AISourceOrigin.UNKNOWN
    ownership_scope: AISourceOwnership = AISourceOwnership.UNKNOWN
    owner_incident_reference: str | None = None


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


class AIQuotaExceededError(Exception):
    """An AI generation request or provider token budget has been exhausted."""

    def __init__(self, message: str, *, retry_after_seconds: float | None = None) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds
