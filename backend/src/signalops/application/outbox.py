from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from signalops.application.authentication import AuthenticationService
from signalops.application.outbox_ports import OutboxRepository
from signalops.domain.identity import Capability, Principal, Role
from signalops.domain.outbox import (
    OutboxConflictError,
    OutboxEvent,
    OutboxNotFoundError,
    OutboxStatus,
)


class OutboxOperationsService:
    def __init__(self, repository: OutboxRepository) -> None:
        self._repository = repository

    @staticmethod
    def _require_admin(principal: Principal) -> None:
        AuthenticationService.require(principal, Capability.MANAGE_ORGANIZATION)
        if principal.role != Role.ADMIN:
            raise OutboxNotFoundError("Outbox event not found")

    async def list_events(
        self,
        principal: Principal,
        *,
        status: OutboxStatus | None,
        event_type: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[OutboxEvent], int]:
        self._require_admin(principal)
        return await self._repository.list_events(
            principal.organization_id,
            status=status,
            event_type=event_type.strip() if event_type else None,
            offset=offset,
            limit=limit,
        )

    async def get_event(self, principal: Principal, event_id: UUID) -> OutboxEvent:
        self._require_admin(principal)
        event = await self._repository.get_event(principal.organization_id, event_id)
        if event is None:
            raise OutboxNotFoundError("Outbox event not found")
        return event

    async def retry_event(self, principal: Principal, event_id: UUID) -> OutboxEvent:
        self._require_admin(principal)
        current = await self._repository.get_event(principal.organization_id, event_id)
        if current is None:
            raise OutboxNotFoundError("Outbox event not found")
        if current.status not in {OutboxStatus.FAILED, OutboxStatus.DEAD_LETTER}:
            raise OutboxConflictError("Only failed or dead-letter events can be retried")
        retried = await self._repository.retry_event(
            principal.organization_id, event_id, datetime.now(UTC)
        )
        if retried is None:
            raise OutboxConflictError("The outbox event changed before it could be retried")
        return retried
