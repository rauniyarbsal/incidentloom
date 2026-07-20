from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

from signalops.interfaces.api.dependencies import (
    InvestigationServiceDependency,
    PrincipalDependency,
    limit_investigation_mutation,
)
from signalops.interfaces.api.investigation_schemas import (
    EvidenceCreateRequest,
    EvidenceResponse,
    TimelineEventCreateRequest,
    TimelineEventResponse,
)

router = APIRouter(prefix="/incidents/{incident_id}", tags=["incident investigation"])


@router.get("/timeline", response_model=list[TimelineEventResponse])
async def list_timeline(
    incident_id: UUID, principal: PrincipalDependency, investigation: InvestigationServiceDependency
) -> list[TimelineEventResponse]:
    events = await investigation.list_timeline(principal, incident_id)
    return [TimelineEventResponse.from_domain(event) for event in events]


@router.post("/timeline", response_model=TimelineEventResponse, status_code=status.HTTP_201_CREATED)
async def add_timeline_event(
    incident_id: UUID,
    payload: TimelineEventCreateRequest,
    principal: PrincipalDependency,
    investigation: InvestigationServiceDependency,
    _rate_limit: Annotated[None, Depends(limit_investigation_mutation)],
) -> TimelineEventResponse:
    event = await investigation.add_timeline_event(
        principal,
        incident_id,
        kind=payload.kind,
        message=payload.message,
        occurred_at=payload.occurred_at,
        metadata=payload.metadata,
    )
    return TimelineEventResponse.from_domain(event)


@router.get("/evidence", response_model=list[EvidenceResponse])
async def list_evidence(
    incident_id: UUID, principal: PrincipalDependency, investigation: InvestigationServiceDependency
) -> list[EvidenceResponse]:
    items = await investigation.list_evidence(principal, incident_id)
    return [EvidenceResponse.from_domain(item) for item in items]


@router.post("/evidence", response_model=EvidenceResponse, status_code=status.HTTP_201_CREATED)
async def create_evidence(
    incident_id: UUID,
    payload: EvidenceCreateRequest,
    principal: PrincipalDependency,
    investigation: InvestigationServiceDependency,
    _rate_limit: Annotated[None, Depends(limit_investigation_mutation)],
) -> EvidenceResponse:
    item = await investigation.create_evidence(
        principal,
        incident_id,
        service_id=payload.service_id,
        source_type=payload.source_type,
        title=payload.title,
        content=payload.content,
        external_url=str(payload.external_url) if payload.external_url else None,
        occurred_at=payload.occurred_at,
        metadata=payload.metadata,
    )
    return EvidenceResponse.from_domain(item)
