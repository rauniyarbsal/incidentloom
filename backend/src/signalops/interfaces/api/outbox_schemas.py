from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from signalops.domain.outbox import OutboxEvent, OutboxStatus


class OutboxEventResponse(BaseModel):
    id: UUID
    organization_id: UUID = Field(serialization_alias="organizationId")
    aggregate_type: str = Field(serialization_alias="aggregateType")
    aggregate_id: UUID = Field(serialization_alias="aggregateId")
    event_type: str = Field(serialization_alias="eventType")
    payload: dict[str, Any]
    status: OutboxStatus
    available_at: datetime = Field(serialization_alias="availableAt")
    claimed_at: datetime | None = Field(serialization_alias="claimedAt")
    completed_at: datetime | None = Field(serialization_alias="completedAt")
    attempts: int
    max_attempts: int = Field(serialization_alias="maxAttempts")
    last_error: str | None = Field(serialization_alias="lastError")
    created_at: datetime = Field(serialization_alias="createdAt")
    updated_at: datetime = Field(serialization_alias="updatedAt")

    @classmethod
    def from_domain(cls, event: OutboxEvent) -> OutboxEventResponse:
        return cls(**{field: getattr(event, field) for field in event.__dataclass_fields__})


class OutboxListResponse(BaseModel):
    items: list[OutboxEventResponse]
    total: int
    offset: int
    limit: int
