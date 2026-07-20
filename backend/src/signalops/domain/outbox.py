from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID


class OutboxStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    DEAD_LETTER = "dead_letter"


class OutboxEventType(StrEnum):
    AI_BRIEFING_REQUESTED = "ai.briefing_requested"
    INCIDENT_CREATED = "incident.created"
    INCIDENT_UPDATED = "incident.updated"
    INCIDENT_TRANSITIONED = "incident.transitioned"
    TIMELINE_EVENT_CREATED = "timeline.event_created"
    EVIDENCE_CREATED = "evidence.created"
    RUNBOOK_CREATED = "runbook.created"
    RUNBOOK_UPDATED = "runbook.updated"
    RELATED_INCIDENT_CREATED = "related_incident.created"
    SERVICE_CREATED = "service.created"
    SERVICE_UPDATED = "service.updated"


@dataclass(frozen=True, slots=True)
class OutboxEvent:
    id: UUID
    organization_id: UUID
    aggregate_type: str
    aggregate_id: UUID
    event_type: str
    payload: dict[str, Any]
    status: OutboxStatus
    available_at: datetime
    claimed_at: datetime | None
    completed_at: datetime | None
    attempts: int
    max_attempts: int
    last_error: str | None
    created_at: datetime
    updated_at: datetime


class OutboxNotFoundError(Exception):
    """An outbox event does not exist within the organization."""


class OutboxConflictError(Exception):
    """An outbox operation conflicts with the event's current state."""
