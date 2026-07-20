from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Query, Response, status

from signalops.domain.knowledge import KnowledgeConflictError, RunbookStatus
from signalops.interfaces.api.dependencies import KnowledgeServiceDependency, PrincipalDependency
from signalops.interfaces.api.knowledge_schemas import (
    RelatedIncidentCreateRequest,
    RelatedIncidentResponse,
    RunbookCreateRequest,
    RunbookListResponse,
    RunbookResponse,
    RunbookUpdateRequest,
)

router = APIRouter(tags=["operational knowledge"])


def parse_if_match(value: str | None) -> int:
    if not value:
        raise KnowledgeConflictError("If-Match is required")
    try:
        return int(value.strip('"'))
    except ValueError as exc:
        raise KnowledgeConflictError("If-Match must contain a resource version") from exc


@router.get("/runbooks", response_model=RunbookListResponse)
async def list_runbooks(
    principal: PrincipalDependency,
    knowledge: KnowledgeServiceDependency,
    runbook_status: Annotated[RunbookStatus | None, Query(alias="status")] = None,
    service_id: Annotated[UUID | None, Query(alias="serviceId")] = None,
    query: Annotated[str | None, Query(max_length=120)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> RunbookListResponse:
    items, total = await knowledge.list_runbooks(
        principal,
        status=runbook_status,
        service_id=service_id,
        query=query,
        offset=offset,
        limit=limit,
    )
    return RunbookListResponse(
        items=[RunbookResponse.from_domain(item) for item in items],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.post("/runbooks", response_model=RunbookResponse, status_code=status.HTTP_201_CREATED)
async def create_runbook(
    payload: RunbookCreateRequest,
    principal: PrincipalDependency,
    knowledge: KnowledgeServiceDependency,
) -> RunbookResponse:
    runbook = await knowledge.create_runbook(
        principal,
        service_id=payload.service_id,
        title=payload.title,
        slug=payload.slug,
        summary=payload.summary,
        body=payload.body,
        status=payload.status,
    )
    return RunbookResponse.from_domain(runbook)


@router.get("/runbooks/{runbook_id}", response_model=RunbookResponse)
async def get_runbook(
    runbook_id: UUID,
    response: Response,
    principal: PrincipalDependency,
    knowledge: KnowledgeServiceDependency,
) -> RunbookResponse:
    runbook = await knowledge.get_runbook(principal, runbook_id)
    response.headers["ETag"] = f'"{runbook.version}"'
    return RunbookResponse.from_domain(runbook)


@router.patch("/runbooks/{runbook_id}", response_model=RunbookResponse)
async def update_runbook(
    runbook_id: UUID,
    payload: RunbookUpdateRequest,
    response: Response,
    principal: PrincipalDependency,
    knowledge: KnowledgeServiceDependency,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> RunbookResponse:
    runbook = await knowledge.update_runbook(
        principal, runbook_id, parse_if_match(if_match), payload.changes()
    )
    response.headers["ETag"] = f'"{runbook.version}"'
    return RunbookResponse.from_domain(runbook)


@router.get("/incidents/{incident_id}/related", response_model=list[RelatedIncidentResponse])
async def list_related(
    incident_id: UUID, principal: PrincipalDependency, knowledge: KnowledgeServiceDependency
) -> list[RelatedIncidentResponse]:
    return [
        RelatedIncidentResponse.from_domain(link)
        for link in await knowledge.list_related(principal, incident_id)
    ]


@router.post(
    "/incidents/{incident_id}/related",
    response_model=RelatedIncidentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_related(
    incident_id: UUID,
    payload: RelatedIncidentCreateRequest,
    principal: PrincipalDependency,
    knowledge: KnowledgeServiceDependency,
) -> RelatedIncidentResponse:
    link = await knowledge.create_related(
        principal,
        incident_id,
        related_incident_id=payload.related_incident_id,
        relationship_type=payload.relationship_type,
        note=payload.note,
    )
    return RelatedIncidentResponse.from_domain(link)
