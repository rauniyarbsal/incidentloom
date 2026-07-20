from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from signalops.application.investigation import InvestigationService
from signalops.domain.identity import AuthorizationError, Principal, Role
from signalops.domain.incident import IncidentNotFoundError
from signalops.domain.investigation import (
    EvidenceItem,
    EvidenceSourceType,
    TimelineEvent,
    TimelineEventKind,
)


def principal(organization_id: UUID, role: Role = Role.ADMIN) -> Principal:
    return Principal(
        uuid4(), organization_id, uuid4(), "ops@example.com", "Operator", "Org", "org", role
    )


class InMemoryInvestigationRepository:
    def __init__(self, organization_id: UUID, incident_id: UUID) -> None:
        self.organization_id = organization_id
        self.incident_id = incident_id
        self.services: set[UUID] = set()
        self.timeline: list[TimelineEvent] = []
        self.evidence: list[EvidenceItem] = []

    async def incident_exists(self, organization_id: UUID, incident_id: UUID) -> bool:
        return organization_id == self.organization_id and incident_id == self.incident_id

    async def service_exists(self, organization_id: UUID, service_id: UUID) -> bool:
        return organization_id == self.organization_id and service_id in self.services

    async def list_timeline(self, organization_id: UUID, incident_id: UUID) -> list[TimelineEvent]:
        return (
            list(self.timeline) if await self.incident_exists(organization_id, incident_id) else []
        )

    async def append_timeline_event(
        self,
        organization_id: UUID,
        incident_id: UUID,
        *,
        kind: TimelineEventKind,
        message: str,
        occurred_at: datetime,
        actor_user_id: UUID | None,
        metadata: dict[str, Any],
    ) -> TimelineEvent:
        event = TimelineEvent(
            uuid4(),
            organization_id,
            incident_id,
            kind,
            message,
            occurred_at,
            actor_user_id,
            "Operator",
            metadata,
            datetime.now(UTC),
        )
        self.timeline.append(event)
        return event

    async def list_evidence(self, organization_id: UUID, incident_id: UUID) -> list[EvidenceItem]:
        return (
            list(self.evidence) if await self.incident_exists(organization_id, incident_id) else []
        )

    async def create_evidence(
        self,
        organization_id: UUID,
        incident_id: UUID,
        *,
        service_id: UUID | None,
        source_type: EvidenceSourceType,
        title: str,
        content: str,
        external_url: str | None,
        occurred_at: datetime | None,
        metadata: dict[str, Any],
        created_by_user_id: UUID,
    ) -> EvidenceItem:
        item = EvidenceItem(
            uuid4(),
            organization_id,
            incident_id,
            None,
            source_type,
            title,
            content,
            external_url,
            occurred_at,
            metadata,
            created_by_user_id,
            "Operator",
            datetime.now(UTC),
            datetime.now(UTC),
        )
        self.evidence.append(item)
        return item


async def test_create_note_and_decision_and_append_only_contract() -> None:
    org, incident = uuid4(), uuid4()
    repo = InMemoryInvestigationRepository(org, incident)
    service = InvestigationService(repo)
    actor = principal(org, Role.RESPONDER)
    note = await service.add_timeline_event(
        actor,
        incident,
        kind=TimelineEventKind.NOTE,
        message="Checked gateway logs",
        occurred_at=None,
        metadata={},
    )
    decision = await service.add_timeline_event(
        actor,
        incident,
        kind=TimelineEventKind.DECISION,
        message="Pause deploys",
        occurred_at=None,
        metadata={"owner": "platform"},
    )
    assert [item.kind for item in await service.list_timeline(actor, incident)] == [
        note.kind,
        decision.kind,
    ]
    assert not hasattr(service, "update_timeline_event") and not hasattr(
        service, "delete_timeline_event"
    )


async def test_create_and_list_evidence_with_org_and_service_validation() -> None:
    org, incident, service_id = uuid4(), uuid4(), uuid4()
    repo = InMemoryInvestigationRepository(org, incident)
    repo.services.add(service_id)
    service = InvestigationService(repo)
    actor = principal(org)
    created = await service.create_evidence(
        actor,
        incident,
        service_id=service_id,
        source_type=EvidenceSourceType.LOG,
        title="Gateway sample",
        content="Connection reset",
        external_url=None,
        occurred_at=None,
        metadata={"host": "gateway-1"},
    )
    assert (await service.list_evidence(actor, incident))[0].id == created.id
    with pytest.raises(IncidentNotFoundError):
        await service.list_evidence(principal(uuid4()), incident)
    with pytest.raises(IncidentNotFoundError):
        await service.create_evidence(
            actor,
            incident,
            service_id=uuid4(),
            source_type=EvidenceSourceType.LOG,
            title="Unknown",
            content="Missing service",
            external_url=None,
            occurred_at=None,
            metadata={},
        )


async def test_viewer_can_read_but_cannot_add_investigation_records() -> None:
    org, incident = uuid4(), uuid4()
    service = InvestigationService(InMemoryInvestigationRepository(org, incident))
    viewer = principal(org, Role.VIEWER)
    assert await service.list_timeline(viewer, incident) == []
    assert await service.list_evidence(viewer, incident) == []
    with pytest.raises(AuthorizationError):
        await service.add_timeline_event(
            viewer,
            incident,
            kind=TimelineEventKind.NOTE,
            message="Denied",
            occurred_at=None,
            metadata={},
        )


async def test_investigation_routes_reject_unauthenticated_and_mutation_routes_are_append_only(
    client: AsyncClient,
) -> None:
    incident = uuid4()
    assert (await client.get(f"/api/v1/incidents/{incident}/timeline")).status_code == 401
    assert (await client.post(f"/api/v1/incidents/{incident}/evidence", json={})).status_code == 401
    assert (
        await client.patch(f"/api/v1/incidents/{incident}/timeline/{uuid4()}", json={})
    ).status_code == 404
    assert (
        await client.delete(f"/api/v1/incidents/{incident}/evidence/{uuid4()}")
    ).status_code == 404
