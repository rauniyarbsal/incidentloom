from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from signalops.domain.search import RetrievalMode, SearchResult, SearchResultType


class SearchResultResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    id: UUID
    type: SearchResultType
    title: str
    excerpt: str
    matched_field: str = Field(serialization_alias="matchedField")
    entity_url: str = Field(serialization_alias="entityUrl")
    related_incident_id: UUID | None = Field(serialization_alias="relatedIncidentId")
    related_service_id: UUID | None = Field(serialization_alias="relatedServiceId")
    occurred_at: datetime | None = Field(serialization_alias="occurredAt")
    updated_at: datetime | None = Field(serialization_alias="updatedAt")
    score: float
    retrieval_mode: RetrievalMode = Field(serialization_alias="retrievalMode")
    source_entity_id: UUID = Field(serialization_alias="sourceEntityId")
    citation_label: str | None = Field(serialization_alias="citationLabel")

    @classmethod
    def from_domain(cls, result: SearchResult) -> SearchResultResponse:
        return cls(
            id=result.id,
            type=result.type,
            title=result.title,
            excerpt=result.excerpt,
            matched_field=result.matched_field,
            entity_url=result.entity_url,
            related_incident_id=result.related_incident_id,
            related_service_id=result.related_service_id,
            occurred_at=result.occurred_at,
            updated_at=result.updated_at,
            score=result.score,
            retrieval_mode=result.retrieval_mode,
            source_entity_id=result.source_entity_id or result.id,
            citation_label=result.citation_label,
        )


class SearchResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    items: list[SearchResultResponse]
    retrieval_mode: RetrievalMode = Field(serialization_alias="retrievalMode")
    total: int
    offset: int
    limit: int
