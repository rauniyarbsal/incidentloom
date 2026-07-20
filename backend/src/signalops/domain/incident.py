from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from signalops.domain.service_catalog import Service


class Severity(StrEnum):
    SEV1 = "sev1"
    SEV2 = "sev2"
    SEV3 = "sev3"
    SEV4 = "sev4"


class IncidentStatus(StrEnum):
    TRIGGERED = "triggered"
    ACKNOWLEDGED = "acknowledged"
    INVESTIGATING = "investigating"
    MITIGATED = "mitigated"
    RESOLVED = "resolved"
    CLOSED = "closed"


FORWARD_TRANSITIONS: dict[IncidentStatus, IncidentStatus] = {
    IncidentStatus.TRIGGERED: IncidentStatus.ACKNOWLEDGED,
    IncidentStatus.ACKNOWLEDGED: IncidentStatus.INVESTIGATING,
    IncidentStatus.INVESTIGATING: IncidentStatus.MITIGATED,
    IncidentStatus.MITIGATED: IncidentStatus.RESOLVED,
    IncidentStatus.RESOLVED: IncidentStatus.CLOSED,
}


def validate_transition(
    current: IncidentStatus, target: IncidentStatus, reason: str | None
) -> None:
    if target == IncidentStatus.INVESTIGATING and current in {
        IncidentStatus.RESOLVED,
        IncidentStatus.CLOSED,
    }:
        if not reason or not reason.strip():
            raise InvalidIncidentTransition("A reason is required when reopening an incident")
        return
    if FORWARD_TRANSITIONS.get(current) != target:
        raise InvalidIncidentTransition(f"Cannot transition from {current.value} to {target.value}")


@dataclass(frozen=True, slots=True)
class AffectedService:
    service: Service
    impact: str | None


@dataclass(frozen=True, slots=True)
class Incident:
    id: UUID
    organization_id: UUID
    number: int
    title: str
    description: str | None
    severity: Severity
    status: IncidentStatus
    impact: str | None
    commander_user_id: UUID | None
    started_at: datetime
    detected_at: datetime
    mitigated_at: datetime | None
    resolved_at: datetime | None
    closed_at: datetime | None
    created_by_user_id: UUID
    affected_services: tuple[AffectedService, ...]
    version: int
    created_at: datetime
    updated_at: datetime


class IncidentNotFoundError(Exception):
    """A tenant-scoped incident was not found."""


class IncidentConflictError(Exception):
    """An incident uniqueness or optimistic-concurrency constraint failed."""


class InvalidIncidentTransition(Exception):
    """The requested lifecycle transition violates incident policy."""
