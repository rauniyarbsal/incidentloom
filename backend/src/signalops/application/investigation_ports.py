from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

from signalops.domain.investigation import (
    EvidenceItem,
    EvidenceSourceType,
    TimelineEvent,
    TimelineEventKind,
)


class InvestigationRepository(Protocol):
    async def incident_exists(self, organization_id: UUID, incident_id: UUID) -> bool: ...
    async def service_exists(self, organization_id: UUID, service_id: UUID) -> bool: ...
    async def list_timeline(
        self, organization_id: UUID, incident_id: UUID
    ) -> list[TimelineEvent]: ...
    async def append_timeline_event(
        self,
        organization_id: UUID,
        incident_id: UUID,
        *,
        kind: TimelineEventKind,
        message: str,
        occurred_at: datetime,
        actor_user_id: UUID | None,
        metadata: dict[str, Any],
    ) -> TimelineEvent: ...
    async def list_evidence(
        self, organization_id: UUID, incident_id: UUID
    ) -> list[EvidenceItem]: ...
    async def create_evidence(
        self,
        organization_id: UUID,
        incident_id: UUID,
        *,
        service_id: UUID | None,
        source_type: EvidenceSourceType,
        title: str,
        content: str,
        external_url: str | None,
        occurred_at: datetime | None,
        metadata: dict[str, Any],
        created_by_user_id: UUID,
    ) -> EvidenceItem: ...
