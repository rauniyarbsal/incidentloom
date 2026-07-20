from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response, status

from signalops.domain.incident import IncidentConflictError, IncidentStatus, Severity
from signalops.interfaces.api.dependencies import (
    IncidentServiceDependency,
    PrincipalDependency,
    limit_incident_mutation,
)
from signalops.interfaces.api.incident_schemas import (
    IncidentCreateRequest,
    IncidentListResponse,
    IncidentResponse,
    IncidentTransitionRequest,
    IncidentUpdateRequest,
)

router = APIRouter(prefix="/incidents", tags=["incidents"])


def parse_if_match(value: str | None) -> int:
    if not value:
        raise IncidentConflictError("If-Match is required")
    try:
        return int(value.strip('"'))
    except ValueError as exc:
        raise IncidentConflictError("If-Match must contain a resource version") from exc


@router.get("", response_model=IncidentListResponse)
async def list_incidents(
    principal: PrincipalDependency,
    incidents: IncidentServiceDependency,
    severity: Severity | None = None,
    incident_status: Annotated[IncidentStatus | None, Query(alias="status")] = None,
    query: Annotated[str | None, Query(max_length=120)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> IncidentListResponse:
    items, total = await incidents.list_incidents(
        principal,
        severity=severity,
        status=incident_status,
        query=query,
        offset=offset,
        limit=limit,
    )
    return IncidentListResponse(
        items=[IncidentResponse.from_domain(item) for item in items],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.post("", response_model=IncidentResponse, status_code=status.HTTP_201_CREATED)
async def create_incident(
    payload: IncidentCreateRequest,
    principal: PrincipalDependency,
    incidents: IncidentServiceDependency,
    _rate_limit: Annotated[None, Depends(limit_incident_mutation)],
) -> IncidentResponse:
    incident = await incidents.create_incident(
        principal,
        title=payload.title,
        description=payload.description,
        severity=payload.severity,
        impact=payload.impact,
        commander_user_id=payload.commander_user_id,
        started_at=payload.started_at,
        detected_at=payload.detected_at,
        affected_services=[(item.service_id, item.impact) for item in payload.affected_services],
    )
    return IncidentResponse.from_domain(incident)


@router.get("/{incident_id}", response_model=IncidentResponse)
async def get_incident(
    incident_id: UUID,
    response: Response,
    principal: PrincipalDependency,
    incidents: IncidentServiceDependency,
    _rate_limit: Annotated[None, Depends(limit_incident_mutation)],
) -> IncidentResponse:
    incident = await incidents.get_incident(principal, incident_id)
    response.headers["ETag"] = f'"{incident.version}"'
    return IncidentResponse.from_domain(incident)


@router.patch("/{incident_id}", response_model=IncidentResponse)
async def update_incident(
    incident_id: UUID,
    payload: IncidentUpdateRequest,
    response: Response,
    principal: PrincipalDependency,
    incidents: IncidentServiceDependency,
    _rate_limit: Annotated[None, Depends(limit_incident_mutation)],
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> IncidentResponse:
    values, affected = payload.changes()
    incident = await incidents.update_incident(
        principal, incident_id, parse_if_match(if_match), values, affected
    )
    response.headers["ETag"] = f'"{incident.version}"'
    return IncidentResponse.from_domain(incident)


@router.post("/{incident_id}/transitions", response_model=IncidentResponse)
async def transition_incident(
    incident_id: UUID,
    payload: IncidentTransitionRequest,
    response: Response,
    principal: PrincipalDependency,
    incidents: IncidentServiceDependency,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> IncidentResponse:
    incident = await incidents.transition(
        principal, incident_id, parse_if_match(if_match), payload.status, payload.reason
    )
    response.headers["ETag"] = f'"{incident.version}"'
    return IncidentResponse.from_domain(incident)
