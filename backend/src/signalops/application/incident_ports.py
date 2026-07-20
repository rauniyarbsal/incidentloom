from __future__ import annotations

from datetime import datetime
from typing import Protocol
from uuid import UUID

from signalops.domain.incident import Incident, IncidentStatus, Severity


class IncidentRepository(Protocol):
    async def services_exist(self, organization_id: UUID, service_ids: set[UUID]) -> bool: ...
    async def list_incidents(
        self,
        organization_id: UUID,
        *,
        severity: Severity | None,
        status: IncidentStatus | None,
        query: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[Incident], int]: ...
    async def get_incident(self, organization_id: UUID, incident_id: UUID) -> Incident | None: ...
    async def create_incident(
        self,
        organization_id: UUID,
        *,
        title: str,
        description: str | None,
        severity: Severity,
        impact: str | None,
        commander_user_id: UUID | None,
        started_at: datetime,
        detected_at: datetime,
        created_by_user_id: UUID,
        affected_services: list[tuple[UUID, str | None]],
    ) -> Incident: ...
    async def update_incident(
        self,
        organization_id: UUID,
        incident_id: UUID,
        expected_version: int,
        values: dict[str, object],
        affected_services: list[tuple[UUID, str | None]] | None,
        timeline_event: tuple[str, str, datetime, UUID | None, dict[str, object]] | None = None,
    ) -> Incident | None: ...
