from __future__ import annotations

from datetime import datetime, timedelta
from typing import Protocol
from uuid import UUID

from signalops.domain.outbox import OutboxEvent, OutboxStatus


class OutboxRepository(Protocol):
    async def list_events(
        self,
        organization_id: UUID,
        *,
        status: OutboxStatus | None,
        event_type: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[OutboxEvent], int]: ...

    async def get_event(self, organization_id: UUID, event_id: UUID) -> OutboxEvent | None: ...

    async def retry_event(
        self, organization_id: UUID, event_id: UUID, now: datetime
    ) -> OutboxEvent | None: ...

    async def claim_events(
        self, *, batch_size: int, now: datetime, lease_timeout: timedelta
    ) -> list[OutboxEvent]: ...

    async def renew_leases(self, events: list[OutboxEvent], now: datetime) -> list[OutboxEvent]: ...

    async def release_events(self, events: list[OutboxEvent], now: datetime) -> int: ...

    async def mark_completed(
        self,
        event_id: UUID,
        completed_at: datetime,
        *,
        claimed_at: datetime | None = None,
        attempts: int | None = None,
    ) -> bool: ...

    async def mark_failed(
        self, event: OutboxEvent, error: str, available_at: datetime, failed_at: datetime
    ) -> OutboxStatus | None: ...
