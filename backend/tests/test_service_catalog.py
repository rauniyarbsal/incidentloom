from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from signalops.application.service_catalog import ServiceCatalogService
from signalops.domain.identity import AuthorizationError, Principal, Role
from signalops.domain.service_catalog import LifecycleStatus, Service, ServiceTier, Team
from signalops.interfaces.api.dependencies import get_current_principal
from signalops.interfaces.api.main import app


def principal(organization_id: UUID, role: Role = Role.ADMIN) -> Principal:
    return Principal(
        user_id=uuid4(),
        organization_id=organization_id,
        membership_id=uuid4(),
        email="catalog@example.com",
        display_name="Catalog User",
        organization_name="Catalog Org",
        organization_slug="catalog-org",
        role=role,
    )


class InMemoryCatalogRepository:
    def __init__(self) -> None:
        self.teams: dict[UUID, Team] = {}
        self.services: dict[UUID, Service] = {}

    async def list_teams(self, organization_id: UUID) -> list[Team]:
        return [team for team in self.teams.values() if team.organization_id == organization_id]

    async def get_team(self, organization_id: UUID, team_id: UUID) -> Team | None:
        team = self.teams.get(team_id)
        return team if team and team.organization_id == organization_id else None

    async def create_team(
        self, organization_id: UUID, name: str, slug: str, description: str | None
    ) -> Team:
        now = datetime.now(UTC)
        team = Team(uuid4(), organization_id, name, slug, description, now, now)
        self.teams[team.id] = team
        return team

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
    ) -> tuple[list[Service], int]:
        items = [item for item in self.services.values() if item.organization_id == organization_id]
        if team_id:
            items = [item for item in items if item.owning_team.id == team_id]
        if tier:
            items = [item for item in items if item.tier == tier]
        if lifecycle_status:
            items = [item for item in items if item.lifecycle_status == lifecycle_status]
        if query:
            items = [
                item
                for item in items
                if query.lower() in f"{item.name} {item.slug} {item.description}".lower()
            ]
        return items[offset : offset + limit], len(items)

    async def get_service(self, organization_id: UUID, service_id: UUID) -> Service | None:
        service = self.services.get(service_id)
        return service if service and service.organization_id == organization_id else None

    async def create_service(self, organization_id: UUID, **values: object) -> Service:
        now = datetime.now(UTC)
        team = self.teams[values["owning_team_id"]]  # type: ignore[index]
        service = Service(
            id=uuid4(),
            organization_id=organization_id,
            owning_team=team,
            name=str(values["name"]),
            slug=str(values["slug"]),
            description=values["description"],  # type: ignore[arg-type]
            tier=values["tier"],  # type: ignore[arg-type]
            lifecycle_status=values["lifecycle_status"],  # type: ignore[arg-type]
            repository_url=values["repository_url"],  # type: ignore[arg-type]
            runbook_url=values["runbook_url"],  # type: ignore[arg-type]
            created_at=now,
            updated_at=now,
            version=1,
        )
        self.services[service.id] = service
        return service

    async def update_service(
        self,
        organization_id: UUID,
        service_id: UUID,
        expected_version: int,
        values: dict[str, object],
    ) -> Service | None:
        service = await self.get_service(organization_id, service_id)
        if service is None or service.version != expected_version:
            return None
        if "owning_team_id" in values:
            values["owning_team"] = self.teams[values.pop("owning_team_id")]  # type: ignore[index]
        updated = replace(
            service, **values, version=service.version + 1, updated_at=datetime.now(UTC)
        )
        self.services[service_id] = updated
        return updated


async def create_fixture(catalog: ServiceCatalogService, admin: Principal) -> tuple[Team, Service]:
    team = await catalog.create_team(admin, "Platform", "platform", "Runtime ownership")
    service = await catalog.create_service(
        admin,
        owning_team_id=team.id,
        name="API Gateway",
        slug="api-gateway",
        description="Public traffic routing",
        tier=ServiceTier.TIER_1,
        lifecycle_status=LifecycleStatus.PRODUCTION,
        repository_url="https://github.com/example/api-gateway",
        runbook_url=None,
    )
    return team, service


async def test_admin_can_create_filter_read_and_update_services() -> None:
    repository = InMemoryCatalogRepository()
    catalog = ServiceCatalogService(repository)
    admin = principal(uuid4())
    team, service = await create_fixture(catalog, admin)

    items, total = await catalog.list_services(
        admin,
        team_id=team.id,
        tier=ServiceTier.TIER_1,
        lifecycle_status=LifecycleStatus.PRODUCTION,
        query="gateway",
        offset=0,
        limit=25,
    )
    detail = await catalog.get_service(admin, service.id)
    updated = await catalog.update_service(
        admin, service.id, service.version, {"lifecycle_status": LifecycleStatus.DEPRECATED}
    )

    assert total == 1 and items[0].id == service.id
    assert detail.owning_team.id == team.id
    assert updated.lifecycle_status == LifecycleStatus.DEPRECATED
    assert updated.version == 2


async def test_repository_contract_enforces_organization_isolation() -> None:
    repository = InMemoryCatalogRepository()
    catalog = ServiceCatalogService(repository)
    first = principal(uuid4())
    second = principal(uuid4())
    _team, service = await create_fixture(catalog, first)

    items, total = await catalog.list_services(
        second, team_id=None, tier=None, lifecycle_status=None, query=None, offset=0, limit=25
    )
    assert items == [] and total == 0
    with pytest.raises(Exception, match="Service not found"):
        await catalog.get_service(second, service.id)


@pytest.mark.parametrize("role", [Role.VIEWER, Role.RESPONDER])
async def test_non_admin_roles_can_read_but_cannot_mutate(role: Role) -> None:
    repository = InMemoryCatalogRepository()
    catalog = ServiceCatalogService(repository)
    admin = principal(uuid4())
    team, _service = await create_fixture(catalog, admin)
    reader = replace(admin, role=role)

    assert len(await catalog.list_teams(reader)) == 1
    with pytest.raises(AuthorizationError):
        await catalog.create_team(reader, "Product", "product", None)
    with pytest.raises(AuthorizationError):
        await catalog.create_service(
            reader,
            owning_team_id=team.id,
            name="Denied",
            slug="denied",
            description=None,
            tier=ServiceTier.TIER_3,
            lifecycle_status=LifecycleStatus.STAGING,
            repository_url=None,
            runbook_url=None,
        )


async def test_service_routes_reject_unauthenticated_requests(client: AsyncClient) -> None:
    assert (await client.get("/api/v1/teams")).status_code == 401
    assert (await client.get("/api/v1/services")).status_code == 401
    assert (await client.post("/api/v1/services", json={})).status_code == 401


@pytest.mark.parametrize("role", [Role.VIEWER, Role.RESPONDER])
async def test_service_routes_reject_non_admin_mutations(client: AsyncClient, role: Role) -> None:
    app.dependency_overrides[get_current_principal] = lambda: principal(uuid4(), role)
    try:
        team_response = await client.post(
            "/api/v1/teams",
            json={"name": "Denied Team", "slug": "denied-team", "description": None},
        )
        service_response = await client.post(
            "/api/v1/services",
            json={
                "owningTeamId": str(uuid4()),
                "name": "Denied Service",
                "slug": "denied-service",
                "tier": "tier_3",
                "lifecycleStatus": "staging",
            },
        )
    finally:
        app.dependency_overrides.clear()
    assert team_response.status_code == 403
    assert service_response.status_code == 403
