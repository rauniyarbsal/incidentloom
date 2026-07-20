from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field

from signalops.domain.investigation import (
    EvidenceItem,
    EvidenceSourceType,
    TimelineEvent,
    TimelineEventKind,
)
from signalops.interfaces.api.catalog_schemas import ServiceResponse, to_camel


class TimelineEventCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", alias_generator=to_camel, populate_by_name=True)
    kind: Literal[TimelineEventKind.NOTE, TimelineEventKind.DECISION]
    message: str = Field(min_length=1, max_length=10000)
    occurred_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class TimelineEventResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    id: UUID
    kind: TimelineEventKind
    message: str
    occurred_at: datetime = Field(serialization_alias="occurredAt")
    actor_user_id: UUID | None = Field(serialization_alias="actorUserId")
    actor_display_name: str | None = Field(serialization_alias="actorDisplayName")
    metadata: dict[str, Any]
    created_at: datetime = Field(serialization_alias="createdAt")

    @classmethod
    def from_domain(cls, event: TimelineEvent) -> TimelineEventResponse:
        return cls(
            id=event.id,
            kind=event.kind,
            message=event.message,
            occurred_at=event.occurred_at,
            actor_user_id=event.actor_user_id,
            actor_display_name=event.actor_display_name,
            metadata=event.metadata,
            created_at=event.created_at,
        )


class EvidenceCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", alias_generator=to_camel, populate_by_name=True)
    service_id: UUID | None = None
    source_type: EvidenceSourceType
    title: str = Field(min_length=1, max_length=240)
    content: str = Field(min_length=1, max_length=50000)
    external_url: AnyHttpUrl | None = None
    occurred_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class EvidenceResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    id: UUID
    service: ServiceResponse | None
    source_type: EvidenceSourceType = Field(serialization_alias="sourceType")
    title: str
    content: str
    external_url: str | None = Field(serialization_alias="externalUrl")
    occurred_at: datetime | None = Field(serialization_alias="occurredAt")
    metadata: dict[str, Any]
    created_by_user_id: UUID = Field(serialization_alias="createdByUserId")
    created_by_display_name: str = Field(serialization_alias="createdByDisplayName")
    created_at: datetime = Field(serialization_alias="createdAt")
    updated_at: datetime = Field(serialization_alias="updatedAt")

    @classmethod
    def from_domain(cls, evidence: EvidenceItem) -> EvidenceResponse:
        return cls(
            id=evidence.id,
            service=ServiceResponse.from_domain(evidence.service) if evidence.service else None,
            source_type=evidence.source_type,
            title=evidence.title,
            content=evidence.content,
            external_url=evidence.external_url,
            occurred_at=evidence.occurred_at,
            metadata=evidence.metadata,
            created_by_user_id=evidence.created_by_user_id,
            created_by_display_name=evidence.created_by_display_name,
            created_at=evidence.created_at,
            updated_at=evidence.updated_at,
        )
