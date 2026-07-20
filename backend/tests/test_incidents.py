from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from signalops.application.incident import IncidentService
from signalops.domain.identity import AuthorizationError, Principal, Role
from signalops.domain.incident import (
    Incident,
    IncidentConflictError,
    IncidentNotFoundError,
    IncidentStatus,
    InvalidIncidentTransition,
    Severity,
)


def principal(organization_id: UUID, role: Role = Role.ADMIN) -> Principal:
    return Principal(
        uuid4(), organization_id, uuid4(), "ops@example.com", "Operator", "Org", "org", role
    )


class InMemoryIncidentRepository:
    def __init__(self) -> None:
        self.incidents: dict[UUID, Incident] = {}
        self.service_ids: set[UUID] = set()
        self.timeline: list[tuple[str, str, datetime, UUID | None, dict[str, object]]] = []

    async def services_exist(self, _organization_id: UUID, service_ids: set[UUID]) -> bool:
        return service_ids <= self.service_ids

    async def list_incidents(
        self, organization_id: UUID, **filters: object
    ) -> tuple[list[Incident], int]:
        items = [
            item for item in self.incidents.values() if item.organization_id == organization_id
        ]
        if filters.get("severity"):
            items = [item for item in items if item.severity == filters["severity"]]
        if filters.get("status"):
            items = [item for item in items if item.status == filters["status"]]
        if filters.get("query"):
            items = [item for item in items if str(filters["query"]).lower() in item.title.lower()]
        offset, limit = int(filters["offset"]), int(filters["limit"])
        return items[offset : offset + limit], len(items)

    async def get_incident(self, organization_id: UUID, incident_id: UUID) -> Incident | None:
        item = self.incidents.get(incident_id)
        return item if item and item.organization_id == organization_id else None

    async def create_incident(self, organization_id: UUID, **values: object) -> Incident:
        now = datetime.now(UTC)
        incident = Incident(
            id=uuid4(),
            organization_id=organization_id,
            number=len(self.incidents) + 1,
            title=str(values["title"]),
            description=values["description"],
            severity=values["severity"],
            status=IncidentStatus.TRIGGERED,
            impact=values["impact"],
            commander_user_id=values["commander_user_id"],
            started_at=values["started_at"],
            detected_at=values["detected_at"],
            mitigated_at=None,
            resolved_at=None,
            closed_at=None,
            created_by_user_id=values["created_by_user_id"],
            affected_services=(),
            version=1,
            created_at=now,
            updated_at=now,
        )  # type: ignore[arg-type]
        self.incidents[incident.id] = incident
        return incident

    async def update_incident(
        self,
        organization_id: UUID,
        incident_id: UUID,
        expected_version: int,
        values: dict[str, object],
        _affected_services: list[tuple[UUID, str | None]] | None,
        timeline_event: tuple[str, str, datetime, UUID | None, dict[str, object]] | None = None,
    ) -> Incident | None:
        incident = await self.get_incident(organization_id, incident_id)
        if incident is None or incident.version != expected_version:
            return None
        if timeline_event:
            self.timeline.append(timeline_event)
        updated = replace(
            incident, **values, version=incident.version + 1, updated_at=datetime.now(UTC)
        )
        self.incidents[incident_id] = updated
        return updated


async def create_fixture(service: IncidentService, actor: Principal) -> Incident:
    now = datetime.now(UTC)
    return await service.create_incident(
        actor,
        title="Gateway errors",
        description="Elevated 5xx",
        severity=Severity.SEV2,
        impact="Some requests failed",
        commander_user_id=None,
        started_at=now,
        detected_at=now,
        affected_services=[],
    )


async def test_create_list_detail_update_filter_and_org_isolation() -> None:
    repo = InMemoryIncidentRepository()
    service = IncidentService(repo)
    admin = principal(uuid4())
    incident = await create_fixture(service, admin)
    updated = await service.update_incident(
        admin, incident.id, 1, {"title": "Gateway recovered"}, None
    )
    items, total = await service.list_incidents(
        admin,
        severity=Severity.SEV2,
        status=IncidentStatus.TRIGGERED,
        query="recovered",
        offset=0,
        limit=25,
    )
    assert total == 1 and items[0].id == incident.id and updated.version == 2
    with pytest.raises(IncidentNotFoundError):
        await service.get_incident(principal(uuid4()), incident.id)


async def test_lifecycle_rules_reopen_and_optimistic_concurrency() -> None:
    repo = InMemoryIncidentRepository()
    service = IncidentService(repo)
    admin = principal(uuid4())
    incident = await create_fixture(service, admin)
    with pytest.raises(InvalidIncidentTransition):
        await service.transition(admin, incident.id, 1, IncidentStatus.RESOLVED, None)
    current = incident
    for target in [
        IncidentStatus.ACKNOWLEDGED,
        IncidentStatus.INVESTIGATING,
        IncidentStatus.MITIGATED,
        IncidentStatus.RESOLVED,
        IncidentStatus.CLOSED,
    ]:
        current = await service.transition(admin, incident.id, current.version, target, None)
    with pytest.raises(InvalidIncidentTransition):
        await service.transition(
            admin, incident.id, current.version, IncidentStatus.INVESTIGATING, None
        )
    reopened = await service.transition(
        admin, incident.id, current.version, IncidentStatus.INVESTIGATING, "Impact returned"
    )
    assert reopened.resolved_at is None and reopened.closed_at is None
    assert repo.timeline[-1][0] == "status_change"
    assert repo.timeline[-1][4]["reason"] == "Impact returned"
    with pytest.raises(IncidentConflictError):
        await service.update_incident(admin, incident.id, current.version, {"title": "stale"}, None)


async def test_affected_services_and_role_permissions() -> None:
    repo = InMemoryIncidentRepository()
    service = IncidentService(repo)
    admin = principal(uuid4())
    service_id = uuid4()
    repo.service_ids.add(service_id)
    now = datetime.now(UTC)
    responder = replace(admin, role=Role.RESPONDER)
    viewer = replace(admin, role=Role.VIEWER)
    created = await service.create_incident(
        responder,
        title="Worker lag",
        description=None,
        severity=Severity.SEV3,
        impact=None,
        commander_user_id=None,
        started_at=now,
        detected_at=now,
        affected_services=[(service_id, "Delayed delivery")],
    )
    assert (await service.get_incident(viewer, created.id)).id == created.id
    with pytest.raises(AuthorizationError):
        await create_fixture(service, viewer)
    with pytest.raises(IncidentNotFoundError):
        await service.create_incident(
            admin,
            title="Unknown service",
            description=None,
            severity=Severity.SEV4,
            impact=None,
            commander_user_id=None,
            started_at=now,
            detected_at=now,
            affected_services=[(uuid4(), None)],
        )


async def test_incident_routes_reject_unauthenticated_requests(client: AsyncClient) -> None:
    assert (await client.get("/api/v1/incidents")).status_code == 401
    assert (await client.post("/api/v1/incidents", json={})).status_code == 401
    assert (await client.get(f"/api/v1/incidents/{uuid4()}")).status_code == 401
