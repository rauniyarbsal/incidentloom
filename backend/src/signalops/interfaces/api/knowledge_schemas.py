from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from signalops.domain.knowledge import RelatedIncidentLink, RelationshipType, Runbook, RunbookStatus
from signalops.interfaces.api.catalog_schemas import ServiceResponse, to_camel


class RunbookCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", alias_generator=to_camel, populate_by_name=True)
    service_id: UUID | None = None
    title: str = Field(min_length=2, max_length=240)
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=120)
    summary: str = Field(min_length=2, max_length=4000)
    body: str = Field(min_length=2, max_length=100000)
    status: RunbookStatus


class RunbookUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", alias_generator=to_camel, populate_by_name=True)
    service_id: UUID | None = None
    title: str | None = Field(default=None, min_length=2, max_length=240)
    slug: str | None = Field(default=None, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=120)
    summary: str | None = Field(default=None, min_length=2, max_length=4000)
    body: str | None = Field(default=None, min_length=2, max_length=100000)
    status: RunbookStatus | None = None

    def changes(self) -> dict[str, object]:
        return self.model_dump(exclude_unset=True)


class RunbookResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    id: UUID
    service: ServiceResponse | None
    title: str
    slug: str
    summary: str
    body: str
    version: int
    status: RunbookStatus
    created_by_user_id: UUID = Field(serialization_alias="createdByUserId")
    created_by_display_name: str = Field(serialization_alias="createdByDisplayName")
    created_at: datetime = Field(serialization_alias="createdAt")
    updated_at: datetime = Field(serialization_alias="updatedAt")

    @classmethod
    def from_domain(cls, runbook: Runbook) -> RunbookResponse:
        return cls(
            id=runbook.id,
            service=ServiceResponse.from_domain(runbook.service) if runbook.service else None,
            title=runbook.title,
            slug=runbook.slug,
            summary=runbook.summary,
            body=runbook.body,
            version=runbook.version,
            status=runbook.status,
            created_by_user_id=runbook.created_by_user_id,
            created_by_display_name=runbook.created_by_display_name,
            created_at=runbook.created_at,
            updated_at=runbook.updated_at,
        )


class RunbookListResponse(BaseModel):
    items: list[RunbookResponse]
    total: int
    offset: int
    limit: int


class RelatedIncidentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", alias_generator=to_camel, populate_by_name=True)
    related_incident_id: UUID
    relationship_type: RelationshipType
    note: str | None = Field(default=None, max_length=4000)


class IncidentReferenceResponse(BaseModel):
    id: UUID
    number: int
    title: str
    severity: str
    status: str
    impact: str | None


class RelatedIncidentResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    id: UUID
    related_incident: IncidentReferenceResponse = Field(serialization_alias="relatedIncident")
    relationship_type: RelationshipType = Field(serialization_alias="relationshipType")
    note: str | None
    created_by_display_name: str = Field(serialization_alias="createdByDisplayName")
    created_at: datetime = Field(serialization_alias="createdAt")

    @classmethod
    def from_domain(cls, link: RelatedIncidentLink) -> RelatedIncidentResponse:
        incident = link.related_incident
        return cls(
            id=link.id,
            related_incident=IncidentReferenceResponse(
                id=incident.id,
                number=incident.number,
                title=incident.title,
                severity=incident.severity.value,
                status=incident.status.value,
                impact=incident.impact,
            ),
            relationship_type=link.relationship_type,
            note=link.note,
            created_by_display_name=link.created_by_display_name,
            created_at=link.created_at,
        )
