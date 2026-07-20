from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from signalops.domain.outbox import OutboxStatus
from signalops.interfaces.api.dependencies import OutboxServiceDependency, PrincipalDependency
from signalops.interfaces.api.outbox_schemas import OutboxEventResponse, OutboxListResponse

router = APIRouter(prefix="/operations/outbox", tags=["operations"])


@router.get("", response_model=OutboxListResponse)
async def list_outbox_events(
    principal: PrincipalDependency,
    service: OutboxServiceDependency,
    status: OutboxStatus | None = None,
    event_type: Annotated[str | None, Query(alias="eventType", max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> OutboxListResponse:
    events, total = await service.list_events(
        principal,
        status=status,
        event_type=event_type,
        offset=offset,
        limit=limit,
    )
    return OutboxListResponse(
        items=[OutboxEventResponse.from_domain(event) for event in events],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get("/{event_id}", response_model=OutboxEventResponse)
async def get_outbox_event(
    event_id: UUID, principal: PrincipalDependency, service: OutboxServiceDependency
) -> OutboxEventResponse:
    return OutboxEventResponse.from_domain(await service.get_event(principal, event_id))


@router.post("/{event_id}/retry", response_model=OutboxEventResponse)
async def retry_outbox_event(
    event_id: UUID, principal: PrincipalDependency, service: OutboxServiceDependency
) -> OutboxEventResponse:
    return OutboxEventResponse.from_domain(await service.retry_event(principal, event_id))
