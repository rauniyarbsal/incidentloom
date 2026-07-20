from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from signalops.application.outbox import OutboxOperationsService
from signalops.application.outbox_worker import OutboxProcessor
from signalops.domain.identity import AuthorizationError, Principal, Role
from signalops.domain.outbox import (
    OutboxEvent,
    OutboxEventType,
    OutboxNotFoundError,
    OutboxStatus,
)
from signalops.infrastructure.database.models import OutboxEventModel
from signalops.infrastructure.repositories.outbox import enqueue_outbox


def principal(organization_id: UUID, role: Role = Role.ADMIN) -> Principal:
    return Principal(
        uuid4(), organization_id, uuid4(), "admin@example.com", "Admin", "Org", "org", role
    )


def event(
    organization_id: UUID,
    *,
    status: OutboxStatus = OutboxStatus.PENDING,
    attempts: int = 0,
    max_attempts: int = 3,
) -> OutboxEvent:
    now = datetime.now(UTC)
    return OutboxEvent(
        uuid4(),
        organization_id,
        "incident",
        uuid4(),
        OutboxEventType.INCIDENT_CREATED.value,
        {"source": "test"},
        status,
        now,
        None,
        None,
        attempts,
        max_attempts,
        None,
        now,
        now,
    )


class RecordingSession:
    def __init__(self) -> None:
        self.added: list[object] = []

    def add(self, model: object) -> None:
        self.added.append(model)


def test_domain_writes_enqueue_expected_outbox_event_shapes() -> None:
    session = RecordingSession()
    org = uuid4()
    for aggregate_type, event_type in [
        ("incident", OutboxEventType.INCIDENT_CREATED),
        ("timeline_event", OutboxEventType.TIMELINE_EVENT_CREATED),
        ("evidence", OutboxEventType.EVIDENCE_CREATED),
    ]:
        enqueue_outbox(
            cast(Any, session),
            organization_id=org,
            aggregate_type=aggregate_type,
            aggregate_id=uuid4(),
            event_type=event_type.value,
            payload={"test": True},
        )
    models = cast(list[OutboxEventModel], session.added)
    assert [model.event_type for model in models] == [
        "incident.created",
        "timeline.event_created",
        "evidence.created",
    ]
    assert all(model.organization_id == org and model.status == "pending" for model in models)


class InMemoryOutboxRepository:
    def __init__(self, events: list[OutboxEvent]) -> None:
        self.events = {item.id: item for item in events}
        self._claim_lock = asyncio.Lock()

    async def list_events(
        self, organization_id: UUID, **filters: object
    ) -> tuple[list[OutboxEvent], int]:
        items = [item for item in self.events.values() if item.organization_id == organization_id]
        if filters.get("status"):
            items = [item for item in items if item.status == filters["status"]]
        if filters.get("event_type"):
            items = [item for item in items if item.event_type == filters["event_type"]]
        offset, limit = int(filters["offset"]), int(filters["limit"])
        return items[offset : offset + limit], len(items)

    async def get_event(self, organization_id: UUID, event_id: UUID) -> OutboxEvent | None:
        item = self.events.get(event_id)
        return item if item and item.organization_id == organization_id else None

    async def retry_event(
        self, organization_id: UUID, event_id: UUID, now: datetime
    ) -> OutboxEvent | None:
        item = await self.get_event(organization_id, event_id)
        if not item or item.status not in {OutboxStatus.FAILED, OutboxStatus.DEAD_LETTER}:
            return None
        retried = replace(
            item,
            status=OutboxStatus.PENDING,
            attempts=0,
            available_at=now,
            last_error=None,
        )
        self.events[event_id] = retried
        return retried

    async def claim_events(
        self, *, batch_size: int, now: datetime, lease_timeout: timedelta
    ) -> list[OutboxEvent]:
        del lease_timeout
        async with self._claim_lock:
            available = [
                item
                for item in self.events.values()
                if item.status in {OutboxStatus.PENDING, OutboxStatus.FAILED}
                and item.attempts < item.max_attempts
            ][:batch_size]
            claimed = [
                replace(
                    item,
                    status=OutboxStatus.PROCESSING,
                    attempts=item.attempts + 1,
                    claimed_at=now,
                )
                for item in available
            ]
            for item in claimed:
                self.events[item.id] = item
            return claimed

    async def mark_completed(self, event_id: UUID, completed_at: datetime) -> bool:
        item = self.events[event_id]
        if item.status != OutboxStatus.PROCESSING:
            return False
        self.events[event_id] = replace(
            item,
            status=OutboxStatus.COMPLETED,
            completed_at=completed_at,
            claimed_at=None,
        )
        return True

    async def mark_failed(
        self, item: OutboxEvent, error: str, available_at: datetime, failed_at: datetime
    ) -> OutboxStatus:
        status = (
            OutboxStatus.DEAD_LETTER if item.attempts >= item.max_attempts else OutboxStatus.FAILED
        )
        self.events[item.id] = replace(
            item,
            status=status,
            available_at=available_at,
            claimed_at=None,
            last_error=error,
            updated_at=failed_at,
        )
        return status


async def test_worker_claims_safely_and_success_is_idempotent() -> None:
    item = event(uuid4())
    repository = InMemoryOutboxRepository([item])
    first, second = await asyncio.gather(
        repository.claim_events(batch_size=1, now=datetime.now(UTC), lease_timeout=timedelta(1)),
        repository.claim_events(batch_size=1, now=datetime.now(UTC), lease_timeout=timedelta(1)),
    )
    assert sorted([len(first), len(second)]) == [0, 1]
    repository.events[item.id] = replace(item, status=OutboxStatus.PENDING)
    handled: list[UUID] = []

    async def handler(current: OutboxEvent) -> None:
        handled.append(current.id)

    processor = OutboxProcessor(
        repository,
        {item.event_type: handler},
        batch_size=1,
        lease_timeout=timedelta(seconds=30),
        base_backoff_seconds=1,
    )
    assert await processor.process_batch() == 1
    assert await processor.process_batch() == 0
    assert handled == [item.id]
    assert repository.events[item.id].status == OutboxStatus.COMPLETED


async def test_failing_handler_retries_then_dead_letters() -> None:
    item = event(uuid4(), max_attempts=2)
    repository = InMemoryOutboxRepository([item])

    async def failing(_event: OutboxEvent) -> None:
        raise RuntimeError("temporary failure")

    processor = OutboxProcessor(
        repository,
        {item.event_type: failing},
        batch_size=1,
        lease_timeout=timedelta(seconds=30),
        base_backoff_seconds=1,
        jitter=lambda: 0,
    )
    await processor.process_batch()
    assert repository.events[item.id].status == OutboxStatus.FAILED
    await processor.process_batch()
    assert repository.events[item.id].status == OutboxStatus.DEAD_LETTER
    assert repository.events[item.id].attempts == 2


async def test_admin_retry_org_isolation_and_role_permissions() -> None:
    org = uuid4()
    failed = event(org, status=OutboxStatus.FAILED, attempts=2)
    repository = InMemoryOutboxRepository([failed])
    service = OutboxOperationsService(repository)
    admin = principal(org)
    items, total = await service.list_events(
        admin, status=OutboxStatus.FAILED, event_type=None, offset=0, limit=25
    )
    assert total == 1 and items[0].id == failed.id
    retried = await service.retry_event(admin, failed.id)
    assert retried.status == OutboxStatus.PENDING and retried.attempts == 0
    with pytest.raises(AuthorizationError):
        await service.list_events(
            replace(admin, role=Role.RESPONDER),
            status=None,
            event_type=None,
            offset=0,
            limit=25,
        )
    with pytest.raises(OutboxNotFoundError):
        await service.get_event(principal(uuid4()), failed.id)


async def test_operations_routes_reject_unauthenticated(client: AsyncClient) -> None:
    assert (await client.get("/api/v1/operations/outbox")).status_code == 401
    assert (await client.get(f"/api/v1/operations/outbox/{uuid4()}")).status_code == 401
    assert (await client.post(f"/api/v1/operations/outbox/{uuid4()}/retry")).status_code == 401
