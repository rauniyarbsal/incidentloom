from __future__ import annotations

from uuid import UUID

from signalops.application.authentication import AuthenticationService
from signalops.application.knowledge_ports import KnowledgeRepository
from signalops.domain.identity import Capability, Principal, Role
from signalops.domain.knowledge import (
    KnowledgeConflictError,
    KnowledgeNotFoundError,
    RelatedIncidentLink,
    RelationshipType,
    Runbook,
    RunbookStatus,
)


class KnowledgeService:
    def __init__(self, repository: KnowledgeRepository) -> None:
        self._repository = repository

    async def list_runbooks(
        self,
        principal: Principal,
        *,
        status: RunbookStatus | None,
        service_id: UUID | None,
        query: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[Runbook], int]:
        AuthenticationService.require(principal, Capability.VIEW_RUNBOOKS)
        visible_status = status if principal.role == Role.ADMIN else RunbookStatus.PUBLISHED
        if principal.role != Role.ADMIN and status not in {None, RunbookStatus.PUBLISHED}:
            return [], 0
        return await self._repository.list_runbooks(
            principal.organization_id,
            status=visible_status,
            service_id=service_id,
            query=query,
            offset=offset,
            limit=limit,
        )

    async def get_runbook(self, principal: Principal, runbook_id: UUID) -> Runbook:
        AuthenticationService.require(principal, Capability.VIEW_RUNBOOKS)
        runbook = await self._repository.get_runbook(principal.organization_id, runbook_id)
        if runbook is None or (
            principal.role != Role.ADMIN and runbook.status != RunbookStatus.PUBLISHED
        ):
            raise KnowledgeNotFoundError("Runbook not found")
        return runbook

    async def create_runbook(
        self,
        principal: Principal,
        *,
        service_id: UUID | None,
        title: str,
        slug: str,
        summary: str,
        body: str,
        status: RunbookStatus,
    ) -> Runbook:
        AuthenticationService.require(principal, Capability.MANAGE_RUNBOOKS)
        await self._require_service(principal.organization_id, service_id)
        return await self._repository.create_runbook(
            principal.organization_id,
            service_id=service_id,
            title=title.strip(),
            slug=slug.strip().lower(),
            summary=summary.strip(),
            body=body.strip(),
            status=status,
            created_by_user_id=principal.user_id,
        )

    async def update_runbook(
        self,
        principal: Principal,
        runbook_id: UUID,
        expected_version: int,
        values: dict[str, object],
    ) -> Runbook:
        AuthenticationService.require(principal, Capability.MANAGE_RUNBOOKS)
        if "service_id" in values:
            value = values["service_id"]
            await self._require_service(
                principal.organization_id, value if isinstance(value, UUID) else None
            )
        for field in ("title", "summary", "body"):
            value = values.get(field)
            if isinstance(value, str):
                values[field] = value.strip()
        if "slug" in values:
            values["slug"] = str(values["slug"]).strip().lower()
        updated = await self._repository.update_runbook(
            principal.organization_id, runbook_id, expected_version, values
        )
        if updated is not None:
            return updated
        if await self._repository.get_runbook(principal.organization_id, runbook_id) is None:
            raise KnowledgeNotFoundError("Runbook not found")
        raise KnowledgeConflictError("The runbook was modified by another request")

    async def list_related(
        self, principal: Principal, incident_id: UUID
    ) -> list[RelatedIncidentLink]:
        AuthenticationService.require(principal, Capability.VIEW_INCIDENTS)
        await self._require_incident(principal.organization_id, incident_id)
        return await self._repository.list_related(principal.organization_id, incident_id)

    async def create_related(
        self,
        principal: Principal,
        incident_id: UUID,
        *,
        related_incident_id: UUID,
        relationship_type: RelationshipType,
        note: str | None,
    ) -> RelatedIncidentLink:
        AuthenticationService.require(principal, Capability.MANAGE_INCIDENTS)
        if incident_id == related_incident_id:
            raise KnowledgeConflictError("An incident cannot be related to itself")
        await self._require_incident(principal.organization_id, incident_id)
        await self._require_incident(principal.organization_id, related_incident_id)
        return await self._repository.create_related(
            principal.organization_id,
            incident_id,
            related_incident_id=related_incident_id,
            relationship_type=relationship_type,
            note=note.strip() if note else None,
            created_by_user_id=principal.user_id,
        )

    async def _require_service(self, organization_id: UUID, service_id: UUID | None) -> None:
        if service_id and not await self._repository.service_exists(organization_id, service_id):
            raise KnowledgeNotFoundError("Associated service not found")

    async def _require_incident(self, organization_id: UUID, incident_id: UUID) -> None:
        if not await self._repository.incident_exists(organization_id, incident_id):
            raise KnowledgeNotFoundError("Incident not found")
