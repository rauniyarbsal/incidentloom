from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Query, Response, status

from signalops.domain.service_catalog import CatalogConflictError, LifecycleStatus, ServiceTier
from signalops.interfaces.api.catalog_schemas import (
    ServiceCreateRequest,
    ServiceListResponse,
    ServiceResponse,
    ServiceUpdateRequest,
    TeamCreateRequest,
    TeamResponse,
)
from signalops.interfaces.api.dependencies import PrincipalDependency, ServiceCatalogDependency

router = APIRouter(tags=["service catalog"])


@router.get("/teams", response_model=list[TeamResponse])
async def list_teams(
    principal: PrincipalDependency, catalog: ServiceCatalogDependency
) -> list[TeamResponse]:
    return [TeamResponse.from_domain(team) for team in await catalog.list_teams(principal)]


@router.post("/teams", response_model=TeamResponse, status_code=status.HTTP_201_CREATED)
async def create_team(
    payload: TeamCreateRequest,
    principal: PrincipalDependency,
    catalog: ServiceCatalogDependency,
) -> TeamResponse:
    team = await catalog.create_team(principal, payload.name, payload.slug, payload.description)
    return TeamResponse.from_domain(team)


@router.get("/services", response_model=ServiceListResponse)
async def list_services(
    principal: PrincipalDependency,
    catalog: ServiceCatalogDependency,
    team_id: Annotated[UUID | None, Query(alias="teamId")] = None,
    tier: ServiceTier | None = None,
    lifecycle_status: Annotated[LifecycleStatus | None, Query(alias="lifecycleStatus")] = None,
    query: Annotated[str | None, Query(max_length=120)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> ServiceListResponse:
    services, total = await catalog.list_services(
        principal,
        team_id=team_id,
        tier=tier,
        lifecycle_status=lifecycle_status,
        query=query,
        offset=offset,
        limit=limit,
    )
    return ServiceListResponse(
        items=[ServiceResponse.from_domain(service) for service in services],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.post("/services", response_model=ServiceResponse, status_code=status.HTTP_201_CREATED)
async def create_service(
    payload: ServiceCreateRequest,
    principal: PrincipalDependency,
    catalog: ServiceCatalogDependency,
) -> ServiceResponse:
    service = await catalog.create_service(
        principal,
        owning_team_id=payload.owning_team_id,
        name=payload.name,
        slug=payload.slug,
        description=payload.description,
        tier=payload.tier,
        lifecycle_status=payload.lifecycle_status,
        repository_url=str(payload.repository_url) if payload.repository_url else None,
        runbook_url=str(payload.runbook_url) if payload.runbook_url else None,
    )
    return ServiceResponse.from_domain(service)


@router.get("/services/{service_id}", response_model=ServiceResponse)
async def get_service(
    service_id: UUID,
    response: Response,
    principal: PrincipalDependency,
    catalog: ServiceCatalogDependency,
) -> ServiceResponse:
    service = await catalog.get_service(principal, service_id)
    response.headers["ETag"] = f'"{service.version}"'
    return ServiceResponse.from_domain(service)


@router.patch("/services/{service_id}", response_model=ServiceResponse)
async def update_service(
    service_id: UUID,
    payload: ServiceUpdateRequest,
    response: Response,
    principal: PrincipalDependency,
    catalog: ServiceCatalogDependency,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> ServiceResponse:
    if not if_match:
        raise CatalogConflictError("If-Match is required")
    try:
        expected_version = int(if_match.strip('"'))
    except ValueError as exc:
        raise CatalogConflictError("If-Match must contain a resource version") from exc
    service = await catalog.update_service(
        principal, service_id, expected_version, payload.changes()
    )
    response.headers["ETag"] = f'"{service.version}"'
    return ServiceResponse.from_domain(service)
