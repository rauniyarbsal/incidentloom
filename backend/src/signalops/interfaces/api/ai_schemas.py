from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from signalops.domain.ai import AICitation, AIGeneration, IncidentArtifact


class AICitationResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    id: UUID
    source_type: str = Field(serialization_alias="sourceType")
    source_id: UUID = Field(serialization_alias="sourceId")
    citation_label: str = Field(serialization_alias="citationLabel")
    excerpt: str
    relevance_score: float | None = Field(serialization_alias="relevanceScore")
    entity_url: str = Field(serialization_alias="entityUrl")

    @classmethod
    def from_domain(cls, item: AICitation) -> AICitationResponse:
        return cls(
            id=item.id,
            source_type=item.source_type.value,
            source_id=item.source_id,
            citation_label=item.citation_label,
            excerpt=item.excerpt,
            relevance_score=item.relevance_score,
            entity_url=item.entity_url,
        )


class AIGenerationResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    id: UUID
    incident_id: UUID = Field(serialization_alias="incidentId")
    requested_by_user_id: UUID = Field(serialization_alias="requestedByUserId")
    kind: str
    status: str
    prompt_version: str = Field(serialization_alias="promptVersion")
    provider: str
    model: str
    input_token_count: int | None = Field(serialization_alias="inputTokenCount")
    output_token_count: int | None = Field(serialization_alias="outputTokenCount")
    latency_ms: int | None = Field(serialization_alias="latencyMs")
    draft_content: dict[str, Any] | None = Field(serialization_alias="draftContent")
    warnings: list[str]
    error_message: str | None = Field(serialization_alias="errorMessage")
    citations: list[AICitationResponse]
    created_at: datetime = Field(serialization_alias="createdAt")
    started_at: datetime | None = Field(serialization_alias="startedAt")
    completed_at: datetime | None = Field(serialization_alias="completedAt")

    @classmethod
    def from_domain(cls, item: AIGeneration) -> AIGenerationResponse:
        return cls(
            id=item.id,
            incident_id=item.incident_id,
            requested_by_user_id=item.requested_by_user_id,
            kind=item.kind.value,
            status=item.status.value,
            prompt_version=item.prompt_version,
            provider=item.provider,
            model=item.model,
            input_token_count=item.input_token_count,
            output_token_count=item.output_token_count,
            latency_ms=item.latency_ms,
            draft_content=item.draft_content,
            warnings=item.warnings,
            error_message=item.error_message,
            citations=[AICitationResponse.from_domain(value) for value in item.citations],
            created_at=item.created_at,
            started_at=item.started_at,
            completed_at=item.completed_at,
        )


class IncidentArtifactResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    id: UUID
    incident_id: UUID = Field(serialization_alias="incidentId")
    artifact_type: str = Field(serialization_alias="artifactType")
    title: str
    content: dict[str, Any]
    accepted_generation_id: UUID | None = Field(serialization_alias="acceptedGenerationId")
    accepted_by_user_id: UUID = Field(serialization_alias="acceptedByUserId")
    accepted_by_display_name: str | None = Field(serialization_alias="acceptedByDisplayName")
    created_at: datetime = Field(serialization_alias="createdAt")
    updated_at: datetime = Field(serialization_alias="updatedAt")
    version: int

    @classmethod
    def from_domain(cls, item: IncidentArtifact) -> IncidentArtifactResponse:
        return cls(
            id=item.id,
            incident_id=item.incident_id,
            artifact_type=item.artifact_type,
            title=item.title,
            content=item.content,
            accepted_generation_id=item.accepted_generation_id,
            accepted_by_user_id=item.accepted_by_user_id,
            accepted_by_display_name=item.accepted_by_display_name,
            created_at=item.created_at,
            updated_at=item.updated_at,
            version=item.version,
        )
