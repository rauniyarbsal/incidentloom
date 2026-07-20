from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class ServiceTier(StrEnum):
    TIER_1 = "tier_1"
    TIER_2 = "tier_2"
    TIER_3 = "tier_3"
    INTERNAL = "internal"


class LifecycleStatus(StrEnum):
    PRODUCTION = "production"
    STAGING = "staging"
    DEPRECATED = "deprecated"
    RETIRED = "retired"


@dataclass(frozen=True, slots=True)
class Team:
    id: UUID
    organization_id: UUID
    name: str
    slug: str
    description: str | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class Service:
    id: UUID
    organization_id: UUID
    owning_team: Team
    name: str
    slug: str
    description: str | None
    tier: ServiceTier
    lifecycle_status: LifecycleStatus
    repository_url: str | None
    runbook_url: str | None
    created_at: datetime
    updated_at: datetime
    version: int


class CatalogNotFoundError(Exception):
    """A tenant-scoped catalog resource was not found."""


class CatalogConflictError(Exception):
    """A catalog uniqueness or concurrency constraint was violated."""
