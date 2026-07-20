from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from signalops.application.authentication import AuthenticationService
from signalops.application.incident_ports import IncidentRepository
from signalops.domain.identity import Capability, Principal
from signalops.domain.incident import (
    Incident,
    IncidentConflictError,
    IncidentNotFoundError,
    IncidentStatus,
    Severity,
    validate_transition,
)
from signalops.domain.investigation import TimelineEventKind


class IncidentService:
    def __init__(self, repository: IncidentRepository) -> None:
        self._repository = repository

    async def list_incidents(
        self,
        principal: Principal,
        *,
        severity: Severity | None,
        status: IncidentStatus | None,
        query: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[Incident], int]:
        AuthenticationService.require(principal, Capability.VIEW_INCIDENTS)
        return await self._repository.list_incidents(
            principal.organization_id,
            severity=severity,
            status=status,
            query=query,
            offset=offset,
            limit=limit,
        )

    async def get_incident(self, principal: Principal, incident_id: UUID) -> Incident:
        AuthenticationService.require(principal, Capability.VIEW_INCIDENTS)
        incident = await self._repository.get_incident(principal.organization_id, incident_id)
        if incident is None:
            raise IncidentNotFoundError("Incident not found")
        return incident

    async def create_incident(
        self,
        principal: Principal,
        *,
        title: str,
        description: str | None,
        severity: Severity,
        impact: str | None,
        commander_user_id: UUID | None,
        started_at: datetime,
        detected_at: datetime,
        affected_services: list[tuple[UUID, str | None]],
    ) -> Incident:
        AuthenticationService.require(principal, Capability.MANAGE_INCIDENTS)
        self._validate_times(started_at, detected_at)
        await self._validate_services(principal.organization_id, affected_services)
        return await self._repository.create_incident(
            principal.organization_id,
            title=title.strip(),
            description=description,
            severity=severity,
            impact=impact,
            commander_user_id=commander_user_id,
            started_at=started_at,
            detected_at=detected_at,
            created_by_user_id=principal.user_id,
            affected_services=affected_services,
        )

    async def update_incident(
        self,
        principal: Principal,
        incident_id: UUID,
        expected_version: int,
        values: dict[str, object],
        affected_services: list[tuple[UUID, str | None]] | None,
    ) -> Incident:
        AuthenticationService.require(principal, Capability.MANAGE_INCIDENTS)
        if "started_at" in values or "detected_at" in values:
            current = await self.get_incident(principal, incident_id)
            started_at = values.get("started_at", current.started_at)
            detected_at = values.get("detected_at", current.detected_at)
            if isinstance(started_at, datetime) and isinstance(detected_at, datetime):
                self._validate_times(started_at, detected_at)
        if affected_services is not None:
            await self._validate_services(principal.organization_id, affected_services)
        incident = await self._repository.update_incident(
            principal.organization_id, incident_id, expected_version, values, affected_services
        )
        return await self._resolve_update(principal, incident_id, incident)

    async def transition(
        self,
        principal: Principal,
        incident_id: UUID,
        expected_version: int,
        target: IncidentStatus,
        reason: str | None,
    ) -> Incident:
        AuthenticationService.require(principal, Capability.MANAGE_INCIDENTS)
        current = await self.get_incident(principal, incident_id)
        if current.version != expected_version:
            raise IncidentConflictError("The incident was modified by another request")
        validate_transition(current.status, target, reason)
        now = datetime.now(UTC)
        values: dict[str, object] = {"status": target}
        if target == IncidentStatus.MITIGATED:
            values["mitigated_at"] = now
        elif target == IncidentStatus.RESOLVED:
            values["resolved_at"] = now
        elif target == IncidentStatus.CLOSED:
            values["closed_at"] = now
        elif target == IncidentStatus.INVESTIGATING and current.status in {
            IncidentStatus.RESOLVED,
            IncidentStatus.CLOSED,
        }:
            values.update({"mitigated_at": None, "resolved_at": None, "closed_at": None})
        updated = await self._repository.update_incident(
            principal.organization_id,
            incident_id,
            expected_version,
            values,
            None,
            timeline_event=(
                TimelineEventKind.STATUS_CHANGE.value,
                f"Status changed from {current.status.value} to {target.value}",
                now,
                principal.user_id,
                {
                    "fromStatus": current.status.value,
                    "toStatus": target.value,
                    **({"reason": reason.strip()} if reason else {}),
                },
            ),
        )
        return await self._resolve_update(principal, incident_id, updated)

    async def _resolve_update(
        self, principal: Principal, incident_id: UUID, incident: Incident | None
    ) -> Incident:
        if incident is not None:
            return incident
        if await self._repository.get_incident(principal.organization_id, incident_id) is None:
            raise IncidentNotFoundError("Incident not found")
        raise IncidentConflictError("The incident was modified by another request")

    async def _validate_services(
        self, organization_id: UUID, affected: list[tuple[UUID, str | None]]
    ) -> None:
        ids = [item[0] for item in affected]
        if len(ids) != len(set(ids)):
            raise IncidentConflictError("Affected services must be unique")
        if not await self._repository.services_exist(organization_id, set(ids)):
            raise IncidentNotFoundError("One or more affected services were not found")

    @staticmethod
    def _validate_times(started_at: datetime, detected_at: datetime) -> None:
        if detected_at < started_at:
            raise IncidentConflictError("detectedAt cannot be before startedAt")
