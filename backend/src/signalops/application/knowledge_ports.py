from __future__ import annotations

from typing import Protocol
from uuid import UUID

from signalops.domain.knowledge import RelatedIncidentLink, RelationshipType, Runbook, RunbookStatus


class KnowledgeRepository(Protocol):
    async def service_exists(self, organization_id: UUID, service_id: UUID) -> bool: ...
    async def incident_exists(self, organization_id: UUID, incident_id: UUID) -> bool: ...
    async def list_runbooks(
        self,
        organization_id: UUID,
        *,
        status: RunbookStatus | None,
        service_id: UUID | None,
        query: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[Runbook], int]: ...
    async def get_runbook(self, organization_id: UUID, runbook_id: UUID) -> Runbook | None: ...
    async def create_runbook(
        self,
        organization_id: UUID,
        *,
        service_id: UUID | None,
        title: str,
        slug: str,
        summary: str,
        body: str,
        status: RunbookStatus,
        created_by_user_id: UUID,
    ) -> Runbook: ...
    async def update_runbook(
        self,
        organization_id: UUID,
        runbook_id: UUID,
        expected_version: int,
        values: dict[str, object],
    ) -> Runbook | None: ...
    async def list_related(
        self, organization_id: UUID, source_incident_id: UUID
    ) -> list[RelatedIncidentLink]: ...
    async def create_related(
        self,
        organization_id: UUID,
        source_incident_id: UUID,
        *,
        related_incident_id: UUID,
        relationship_type: RelationshipType,
        note: str | None,
        created_by_user_id: UUID,
    ) -> RelatedIncidentLink: ...
