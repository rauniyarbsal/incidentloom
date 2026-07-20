from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from signalops.domain.incident import IncidentStatus, Severity
from signalops.domain.service_catalog import Service


class RunbookStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class RelationshipType(StrEnum):
    SIMILAR = "similar"
    DUPLICATE = "duplicate"
    REGRESSION = "regression"
    CAUSED_BY = "caused_by"
    FOLLOW_UP = "follow_up"


@dataclass(frozen=True, slots=True)
class Runbook:
    id: UUID
    organization_id: UUID
    service: Service | None
    title: str
    slug: str
    summary: str
    body: str
    version: int
    status: RunbookStatus
    created_by_user_id: UUID
    created_by_display_name: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class IncidentReference:
    id: UUID
    number: int
    title: str
    severity: Severity
    status: IncidentStatus
    impact: str | None


@dataclass(frozen=True, slots=True)
class RelatedIncidentLink:
    id: UUID
    organization_id: UUID
    source_incident_id: UUID
    related_incident: IncidentReference
    relationship_type: RelationshipType
    note: str | None
    created_by_user_id: UUID
    created_by_display_name: str
    created_at: datetime


class KnowledgeNotFoundError(Exception):
    """A tenant-scoped knowledge resource was not found."""


class KnowledgeConflictError(Exception):
    """A knowledge resource conflicts with an existing record or version."""
