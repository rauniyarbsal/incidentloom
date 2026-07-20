from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from signalops.domain.service_catalog import Service


class TimelineEventKind(StrEnum):
    NOTE = "note"
    DECISION = "decision"
    STATUS_CHANGE = "status_change"
    EVIDENCE_ADDED = "evidence_added"
    COMMANDER_UPDATE = "commander_update"
    SERVICE_UPDATE = "service_update"


class EvidenceSourceType(StrEnum):
    LOG = "log"
    METRIC = "metric"
    TRACE = "trace"
    ALERT = "alert"
    DEPLOY = "deploy"
    RUNBOOK = "runbook"
    MANUAL_NOTE = "manual_note"
    EXTERNAL_LINK = "external_link"


@dataclass(frozen=True, slots=True)
class TimelineEvent:
    id: UUID
    organization_id: UUID
    incident_id: UUID
    kind: TimelineEventKind
    message: str
    occurred_at: datetime
    actor_user_id: UUID | None
    actor_display_name: str | None
    metadata: dict[str, Any]
    created_at: datetime


@dataclass(frozen=True, slots=True)
class EvidenceItem:
    id: UUID
    organization_id: UUID
    incident_id: UUID
    service: Service | None
    source_type: EvidenceSourceType
    title: str
    content: str
    external_url: str | None
    occurred_at: datetime | None
    metadata: dict[str, Any]
    created_by_user_id: UUID
    created_by_display_name: str
    created_at: datetime
    updated_at: datetime
