from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field

from signalops.domain.service_catalog import LifecycleStatus, Service, ServiceTier, Team


def to_camel(value: str) -> str:
    head, *tail = value.split("_")
    return head + "".join(part.capitalize() for part in tail)


class TeamCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=63)
    description: str | None = Field(default=None, max_length=2000)


class TeamResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    id: UUID
    name: str
    slug: str
    description: str | None
    created_at: datetime = Field(serialization_alias="createdAt")
    updated_at: datetime = Field(serialization_alias="updatedAt")

    @classmethod
    def from_domain(cls, team: Team) -> TeamResponse:
        return cls(
            id=team.id,
            name=team.name,
            slug=team.slug,
            description=team.description,
            created_at=team.created_at,
            updated_at=team.updated_at,
        )


class ServiceCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", alias_generator=to_camel, populate_by_name=True)
    owning_team_id: UUID
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=63)
    description: str | None = Field(default=None, max_length=4000)
    tier: ServiceTier
    lifecycle_status: LifecycleStatus
    repository_url: AnyHttpUrl | None = None
    runbook_url: AnyHttpUrl | None = None


class ServiceUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", alias_generator=to_camel, populate_by_name=True)
    owning_team_id: UUID | None = None
    name: str | None = Field(default=None, min_length=2, max_length=120)
    slug: str | None = Field(default=None, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=63)
    description: str | None = Field(default=None, max_length=4000)
    tier: ServiceTier | None = None
    lifecycle_status: LifecycleStatus | None = None
    repository_url: AnyHttpUrl | None = None
    runbook_url: AnyHttpUrl | None = None

    def changes(self) -> dict[str, object]:
        values = self.model_dump(exclude_unset=True)
        for field in ("repository_url", "runbook_url"):
            if values.get(field) is not None:
                values[field] = str(values[field])
        return values


class ServiceResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    id: UUID
    name: str
    slug: str
    description: str | None
    tier: ServiceTier
    lifecycle_status: LifecycleStatus = Field(serialization_alias="lifecycleStatus")
    repository_url: str | None = Field(serialization_alias="repositoryUrl")
    runbook_url: str | None = Field(serialization_alias="runbookUrl")
    owning_team: TeamResponse = Field(serialization_alias="owningTeam")
    created_at: datetime = Field(serialization_alias="createdAt")
    updated_at: datetime = Field(serialization_alias="updatedAt")
    version: int

    @classmethod
    def from_domain(cls, service: Service) -> ServiceResponse:
        return cls(
            id=service.id,
            name=service.name,
            slug=service.slug,
            description=service.description,
            tier=service.tier,
            lifecycle_status=service.lifecycle_status,
            repository_url=service.repository_url,
            runbook_url=service.runbook_url,
            owning_team=TeamResponse.from_domain(service.owning_team),
            created_at=service.created_at,
            updated_at=service.updated_at,
            version=service.version,
        )


class ServiceListResponse(BaseModel):
    items: list[ServiceResponse]
    total: int
    offset: int
    limit: int
