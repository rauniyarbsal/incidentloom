from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from signalops.application.knowledge import KnowledgeService
from signalops.domain.identity import AuthorizationError, Principal, Role
from signalops.domain.incident import IncidentStatus, Severity
from signalops.domain.knowledge import (
    IncidentReference,
    KnowledgeConflictError,
    KnowledgeNotFoundError,
    RelatedIncidentLink,
    RelationshipType,
    Runbook,
    RunbookStatus,
)
from signalops.domain.service_catalog import LifecycleStatus, Service, ServiceTier, Team


def principal(organization_id: UUID, role: Role = Role.ADMIN) -> Principal:
    return Principal(
        uuid4(),
        organization_id,
        uuid4(),
        "knowledge@example.com",
        "Knowledge User",
        "Knowledge Org",
        "knowledge-org",
        role,
    )


class InMemoryKnowledgeRepository:
    def __init__(self) -> None:
        self.services: dict[UUID, UUID] = {}
        self.incidents: dict[UUID, tuple[UUID, IncidentReference]] = {}
        self.runbooks: dict[UUID, Runbook] = {}
        self.related: list[RelatedIncidentLink] = []

    async def service_exists(self, organization_id: UUID, service_id: UUID) -> bool:
        return self.services.get(service_id) == organization_id

    async def incident_exists(self, organization_id: UUID, incident_id: UUID) -> bool:
        return incident_id in self.incidents and self.incidents[incident_id][0] == organization_id

    async def list_runbooks(
        self, organization_id: UUID, **filters: object
    ) -> tuple[list[Runbook], int]:
        items = [item for item in self.runbooks.values() if item.organization_id == organization_id]
        if filters.get("status"):
            items = [item for item in items if item.status == filters["status"]]
        if filters.get("service_id"):
            items = [
                item for item in items if item.service and item.service.id == filters["service_id"]
            ]
        if filters.get("query"):
            items = [
                item
                for item in items
                if str(filters["query"]).lower() in f"{item.title} {item.summary}".lower()
            ]
        offset, limit = int(filters["offset"]), int(filters["limit"])
        return items[offset : offset + limit], len(items)

    async def get_runbook(self, organization_id: UUID, runbook_id: UUID) -> Runbook | None:
        item = self.runbooks.get(runbook_id)
        return item if item and item.organization_id == organization_id else None

    async def create_runbook(self, organization_id: UUID, **values: object) -> Runbook:
        if any(
            item.organization_id == organization_id and item.slug == values["slug"]
            for item in self.runbooks.values()
        ):
            raise KnowledgeConflictError("A runbook with this slug already exists")
        now = datetime.now(UTC)
        service_id = values["service_id"]
        associated = None
        if isinstance(service_id, UUID):
            team = Team(uuid4(), organization_id, "Platform", "platform", None, now, now)
            associated = Service(
                service_id,
                organization_id,
                team,
                "Service",
                "service",
                None,
                ServiceTier.TIER_1,
                LifecycleStatus.PRODUCTION,
                None,
                None,
                now,
                now,
                1,
            )
        runbook = Runbook(
            uuid4(),
            organization_id,
            associated,
            str(values["title"]),
            str(values["slug"]),
            str(values["summary"]),
            str(values["body"]),
            1,
            values["status"],
            values["created_by_user_id"],
            "Knowledge User",
            now,
            now,
        )  # type: ignore[arg-type]
        self.runbooks[runbook.id] = runbook
        return runbook

    async def update_runbook(
        self,
        organization_id: UUID,
        runbook_id: UUID,
        expected_version: int,
        values: dict[str, object],
    ) -> Runbook | None:
        item = await self.get_runbook(organization_id, runbook_id)
        if not item or item.version != expected_version:
            return None
        updated = replace(item, **values, version=item.version + 1, updated_at=datetime.now(UTC))
        self.runbooks[runbook_id] = updated
        return updated

    async def list_related(
        self, organization_id: UUID, source_incident_id: UUID
    ) -> list[RelatedIncidentLink]:
        return [
            item
            for item in self.related
            if item.organization_id == organization_id
            and item.source_incident_id == source_incident_id
        ]

    async def create_related(
        self,
        organization_id: UUID,
        source_incident_id: UUID,
        *,
        related_incident_id: UUID,
        relationship_type: RelationshipType,
        note: str | None,
        created_by_user_id: UUID,
    ) -> RelatedIncidentLink:
        if any(
            item.organization_id == organization_id
            and item.source_incident_id == source_incident_id
            and item.related_incident.id == related_incident_id
            and item.relationship_type == relationship_type
            for item in self.related
        ):
            raise KnowledgeConflictError("This related-incident link already exists")
        reference = self.incidents[related_incident_id][1]
        link = RelatedIncidentLink(
            uuid4(),
            organization_id,
            source_incident_id,
            reference,
            relationship_type,
            note,
            created_by_user_id,
            "Knowledge User",
            datetime.now(UTC),
        )
        self.related.append(link)
        return link


def add_incident(repo: InMemoryKnowledgeRepository, organization_id: UUID, number: int) -> UUID:
    incident_id = uuid4()
    repo.incidents[incident_id] = (
        organization_id,
        IncidentReference(
            incident_id,
            number,
            f"Incident {number}",
            Severity.SEV2,
            IncidentStatus.RESOLVED,
            "Customer impact",
        ),
    )
    return incident_id


async def test_admin_create_list_detail_update_runbooks_and_filters() -> None:
    repo = InMemoryKnowledgeRepository()
    org = uuid4()
    admin = principal(org)
    service = KnowledgeService(repo)
    runbook = await service.create_runbook(
        admin,
        service_id=None,
        title="Gateway Recovery",
        slug="gateway-recovery",
        summary="Restore gateway traffic",
        body="Step one",
        status=RunbookStatus.PUBLISHED,
    )
    items, total = await service.list_runbooks(
        admin, status=RunbookStatus.PUBLISHED, service_id=None, query="gateway", offset=0, limit=25
    )
    updated = await service.update_runbook(admin, runbook.id, 1, {"body": "Step one\nStep two"})
    assert total == 1 and items[0].id == runbook.id
    assert (await service.get_runbook(admin, runbook.id)).id == runbook.id
    assert updated.version == 2 and "Step two" in updated.body


async def test_published_visibility_and_service_scope() -> None:
    repo = InMemoryKnowledgeRepository()
    org = uuid4()
    admin = principal(org)
    service = KnowledgeService(repo)
    service_id = uuid4()
    repo.services[service_id] = org
    published = await service.create_runbook(
        admin,
        service_id=service_id,
        title="Published",
        slug="published",
        summary="Published guide",
        body="Steps",
        status=RunbookStatus.PUBLISHED,
    )
    draft = await service.create_runbook(
        admin,
        service_id=None,
        title="Draft",
        slug="draft",
        summary="Draft guide",
        body="Draft steps",
        status=RunbookStatus.DRAFT,
    )
    viewer = replace(admin, role=Role.VIEWER)
    items, total = await service.list_runbooks(
        viewer, status=None, service_id=None, query=None, offset=0, limit=25
    )
    assert total == 1 and items[0].id == published.id
    scoped, scoped_total = await service.list_runbooks(
        viewer, status=None, service_id=service_id, query=None, offset=0, limit=25
    )
    assert scoped_total == 1 and scoped[0].service and scoped[0].service.id == service_id
    with pytest.raises(KnowledgeNotFoundError):
        await service.get_runbook(viewer, draft.id)
    with pytest.raises(KnowledgeNotFoundError):
        await service.create_runbook(
            admin,
            service_id=uuid4(),
            title="Unknown",
            slug="unknown",
            summary="Missing service",
            body="Steps",
            status=RunbookStatus.DRAFT,
        )


async def test_related_links_directional_duplicate_self_org_and_roles() -> None:
    repo = InMemoryKnowledgeRepository()
    org = uuid4()
    service = KnowledgeService(repo)
    source, related = add_incident(repo, org, 1), add_incident(repo, org, 2)
    responder = principal(org, Role.RESPONDER)
    link = await service.create_related(
        responder,
        source,
        related_incident_id=related,
        relationship_type=RelationshipType.SIMILAR,
        note="Same failure mode",
    )
    assert (await service.list_related(replace(responder, role=Role.VIEWER), source))[
        0
    ].id == link.id
    assert await service.list_related(responder, related) == []
    with pytest.raises(KnowledgeConflictError):
        await service.create_related(
            responder,
            source,
            related_incident_id=related,
            relationship_type=RelationshipType.SIMILAR,
            note=None,
        )
    with pytest.raises(KnowledgeConflictError):
        await service.create_related(
            responder,
            source,
            related_incident_id=source,
            relationship_type=RelationshipType.DUPLICATE,
            note=None,
        )
    with pytest.raises(KnowledgeNotFoundError):
        await service.list_related(principal(uuid4()), source)
    with pytest.raises(AuthorizationError):
        await service.create_runbook(
            responder,
            service_id=None,
            title="Denied",
            slug="denied",
            summary="Denied",
            body="Denied",
            status=RunbookStatus.DRAFT,
        )


async def test_knowledge_routes_reject_unauthenticated(client: AsyncClient) -> None:
    assert (await client.get("/api/v1/runbooks")).status_code == 401
    assert (await client.post("/api/v1/runbooks", json={})).status_code == 401
    assert (await client.get(f"/api/v1/incidents/{uuid4()}/related")).status_code == 401
