from __future__ import annotations

from typing import Protocol
from uuid import UUID

from signalops.domain.service_catalog import LifecycleStatus, Service, ServiceTier, Team


class ServiceCatalogRepository(Protocol):
    async def list_teams(self, organization_id: UUID) -> list[Team]: ...
    async def get_team(self, organization_id: UUID, team_id: UUID) -> Team | None: ...
    async def create_team(
        self, organization_id: UUID, name: str, slug: str, description: str | None
    ) -> Team: ...
    async def list_services(
        self,
        organization_id: UUID,
        *,
        team_id: UUID | None,
        tier: ServiceTier | None,
        lifecycle_status: LifecycleStatus | None,
        query: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[Service], int]: ...
    async def get_service(self, organization_id: UUID, service_id: UUID) -> Service | None: ...
    async def create_service(
        self,
        organization_id: UUID,
        *,
        owning_team_id: UUID,
        name: str,
        slug: str,
        description: str | None,
        tier: ServiceTier,
        lifecycle_status: LifecycleStatus,
        repository_url: str | None,
        runbook_url: str | None,
    ) -> Service: ...
    async def update_service(
        self,
        organization_id: UUID,
        service_id: UUID,
        expected_version: int,
        values: dict[str, object],
    ) -> Service | None: ...
