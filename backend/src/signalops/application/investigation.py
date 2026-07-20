from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from signalops.application.authentication import AuthenticationService
from signalops.application.investigation_ports import InvestigationRepository
from signalops.domain.identity import Capability, Principal
from signalops.domain.incident import IncidentNotFoundError
from signalops.domain.investigation import (
    EvidenceItem,
    EvidenceSourceType,
    TimelineEvent,
    TimelineEventKind,
)


class InvestigationService:
    def __init__(self, repository: InvestigationRepository) -> None:
        self._repository = repository

    async def list_timeline(self, principal: Principal, incident_id: UUID) -> list[TimelineEvent]:
        AuthenticationService.require(principal, Capability.VIEW_INCIDENTS)
        await self._require_incident(principal.organization_id, incident_id)
        return await self._repository.list_timeline(principal.organization_id, incident_id)

    async def add_timeline_event(
        self,
        principal: Principal,
        incident_id: UUID,
        *,
        kind: TimelineEventKind,
        message: str,
        occurred_at: datetime | None,
        metadata: dict[str, Any],
    ) -> TimelineEvent:
        AuthenticationService.require(principal, Capability.MANAGE_INCIDENTS)
        if kind not in {TimelineEventKind.NOTE, TimelineEventKind.DECISION}:
            raise ValueError("Responders may only add note or decision timeline events")
        await self._require_incident(principal.organization_id, incident_id)
        return await self._repository.append_timeline_event(
            principal.organization_id,
            incident_id,
            kind=kind,
            message=message.strip(),
            occurred_at=occurred_at or datetime.now(UTC),
            actor_user_id=principal.user_id,
            metadata=metadata,
        )

    async def list_evidence(self, principal: Principal, incident_id: UUID) -> list[EvidenceItem]:
        AuthenticationService.require(principal, Capability.VIEW_INCIDENTS)
        await self._require_incident(principal.organization_id, incident_id)
        return await self._repository.list_evidence(principal.organization_id, incident_id)

    async def create_evidence(
        self,
        principal: Principal,
        incident_id: UUID,
        *,
        service_id: UUID | None,
        source_type: EvidenceSourceType,
        title: str,
        content: str,
        external_url: str | None,
        occurred_at: datetime | None,
        metadata: dict[str, Any],
    ) -> EvidenceItem:
        AuthenticationService.require(principal, Capability.MANAGE_INCIDENTS)
        await self._require_incident(principal.organization_id, incident_id)
        if service_id and not await self._repository.service_exists(
            principal.organization_id, service_id
        ):
            raise IncidentNotFoundError("Associated service not found")
        return await self._repository.create_evidence(
            principal.organization_id,
            incident_id,
            service_id=service_id,
            source_type=source_type,
            title=title.strip(),
            content=content.strip(),
            external_url=external_url,
            occurred_at=occurred_at,
            metadata=metadata,
            created_by_user_id=principal.user_id,
        )

    async def _require_incident(self, organization_id: UUID, incident_id: UUID) -> None:
        if not await self._repository.incident_exists(organization_id, incident_id):
            raise IncidentNotFoundError("Incident not found")
