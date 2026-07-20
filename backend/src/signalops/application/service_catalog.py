from __future__ import annotations

from uuid import UUID

from signalops.application.authentication import AuthenticationService
from signalops.application.catalog_ports import ServiceCatalogRepository
from signalops.domain.identity import Capability, Principal
from signalops.domain.service_catalog import (
    CatalogConflictError,
    CatalogNotFoundError,
    LifecycleStatus,
    Service,
    ServiceTier,
    Team,
)


class ServiceCatalogService:
    def __init__(self, repository: ServiceCatalogRepository) -> None:
        self._repository = repository

    async def list_teams(self, principal: Principal) -> list[Team]:
        AuthenticationService.require(principal, Capability.VIEW_SERVICES)
        return await self._repository.list_teams(principal.organization_id)

    async def create_team(
        self, principal: Principal, name: str, slug: str, description: str | None
    ) -> Team:
        AuthenticationService.require(principal, Capability.MANAGE_SERVICES)
        return await self._repository.create_team(
            principal.organization_id, name.strip(), slug.strip().lower(), description
        )

    async def list_services(
        self,
        principal: Principal,
        *,
        team_id: UUID | None,
        tier: ServiceTier | None,
        lifecycle_status: LifecycleStatus | None,
        query: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[Service], int]:
        AuthenticationService.require(principal, Capability.VIEW_SERVICES)
        return await self._repository.list_services(
            principal.organization_id,
            team_id=team_id,
            tier=tier,
            lifecycle_status=lifecycle_status,
            query=query,
            offset=offset,
            limit=limit,
        )

    async def get_service(self, principal: Principal, service_id: UUID) -> Service:
        AuthenticationService.require(principal, Capability.VIEW_SERVICES)
        service = await self._repository.get_service(principal.organization_id, service_id)
        if service is None:
            raise CatalogNotFoundError("Service not found")
        return service

    async def create_service(
        self,
        principal: Principal,
        *,
        owning_team_id: UUID,
        name: str,
        slug: str,
        description: str | None,
        tier: ServiceTier,
        lifecycle_status: LifecycleStatus,
        repository_url: str | None,
        runbook_url: str | None,
    ) -> Service:
        AuthenticationService.require(principal, Capability.MANAGE_SERVICES)
        await self._require_team(principal.organization_id, owning_team_id)
        return await self._repository.create_service(
            principal.organization_id,
            owning_team_id=owning_team_id,
            name=name.strip(),
            slug=slug.strip().lower(),
            description=description,
            tier=tier,
            lifecycle_status=lifecycle_status,
            repository_url=repository_url,
            runbook_url=runbook_url,
        )

    async def update_service(
        self,
        principal: Principal,
        service_id: UUID,
        expected_version: int,
        values: dict[str, object],
    ) -> Service:
        AuthenticationService.require(principal, Capability.MANAGE_SERVICES)
        if "owning_team_id" in values:
            await self._require_team(principal.organization_id, values["owning_team_id"])
        if "slug" in values:
            values["slug"] = str(values["slug"]).strip().lower()
        if "name" in values:
            values["name"] = str(values["name"]).strip()
        service = await self._repository.update_service(
            principal.organization_id, service_id, expected_version, values
        )
        if service is None:
            existing = await self._repository.get_service(principal.organization_id, service_id)
            if existing is None:
                raise CatalogNotFoundError("Service not found")
            raise CatalogConflictError("The service was modified by another request")
        return service

    async def _require_team(self, organization_id: UUID, team_id: object) -> None:
        if (
            not isinstance(team_id, UUID)
            or await self._repository.get_team(organization_id, team_id) is None
        ):
            raise CatalogNotFoundError("Owning team not found")
