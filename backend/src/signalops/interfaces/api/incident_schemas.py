from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from signalops.domain.incident import Incident, IncidentStatus, Severity
from signalops.interfaces.api.catalog_schemas import ServiceResponse, to_camel


class AffectedServiceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", alias_generator=to_camel, populate_by_name=True)
    service_id: UUID
    impact: str | None = Field(default=None, max_length=2000)


class IncidentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", alias_generator=to_camel, populate_by_name=True)
    title: str = Field(min_length=2, max_length=240)
    description: str | None = Field(default=None, max_length=10000)
    severity: Severity
    impact: str | None = Field(default=None, max_length=4000)
    commander_user_id: UUID | None = None
    started_at: datetime
    detected_at: datetime
    affected_services: list[AffectedServiceRequest] = Field(default_factory=list, max_length=100)


class IncidentUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", alias_generator=to_camel, populate_by_name=True)
    title: str | None = Field(default=None, min_length=2, max_length=240)
    description: str | None = Field(default=None, max_length=10000)
    severity: Severity | None = None
    impact: str | None = Field(default=None, max_length=4000)
    commander_user_id: UUID | None = None
    started_at: datetime | None = None
    detected_at: datetime | None = None
    affected_services: list[AffectedServiceRequest] | None = Field(default=None, max_length=100)

    def changes(self) -> tuple[dict[str, object], list[tuple[UUID, str | None]] | None]:
        values = self.model_dump(exclude_unset=True, exclude={"affected_services"})
        affected = None
        if "affected_services" in self.model_fields_set:
            affected = [(item.service_id, item.impact) for item in self.affected_services or []]
        return values, affected


class IncidentTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: IncidentStatus
    reason: str | None = Field(default=None, max_length=2000)


class AffectedServiceResponse(BaseModel):
    service: ServiceResponse
    impact: str | None


class IncidentResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    id: UUID
    number: int
    title: str
    description: str | None
    severity: Severity
    status: IncidentStatus
    impact: str | None
    commander_user_id: UUID | None = Field(serialization_alias="commanderUserId")
    started_at: datetime = Field(serialization_alias="startedAt")
    detected_at: datetime = Field(serialization_alias="detectedAt")
    mitigated_at: datetime | None = Field(serialization_alias="mitigatedAt")
    resolved_at: datetime | None = Field(serialization_alias="resolvedAt")
    closed_at: datetime | None = Field(serialization_alias="closedAt")
    created_by_user_id: UUID = Field(serialization_alias="createdByUserId")
    affected_services: list[AffectedServiceResponse] = Field(serialization_alias="affectedServices")
    version: int
    created_at: datetime = Field(serialization_alias="createdAt")
    updated_at: datetime = Field(serialization_alias="updatedAt")

    @classmethod
    def from_domain(cls, incident: Incident) -> IncidentResponse:
        return cls(
            id=incident.id,
            number=incident.number,
            title=incident.title,
            description=incident.description,
            severity=incident.severity,
            status=incident.status,
            impact=incident.impact,
            commander_user_id=incident.commander_user_id,
            started_at=incident.started_at,
            detected_at=incident.detected_at,
            mitigated_at=incident.mitigated_at,
            resolved_at=incident.resolved_at,
            closed_at=incident.closed_at,
            created_by_user_id=incident.created_by_user_id,
            affected_services=[
                AffectedServiceResponse(
                    service=ServiceResponse.from_domain(affected.service), impact=affected.impact
                )
                for affected in incident.affected_services
            ],
            version=incident.version,
            created_at=incident.created_at,
            updated_at=incident.updated_at,
        )


class IncidentListResponse(BaseModel):
    items: list[IncidentResponse]
    total: int
    offset: int
    limit: int
