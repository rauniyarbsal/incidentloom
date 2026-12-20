from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import ColumnElement, case, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from signalops.domain.outbox import OutboxEvent, OutboxStatus
from signalops.infrastructure.database.models import OutboxEventModel
from signalops.infrastructure.settings import get_settings


def enqueue_outbox(
    session: AsyncSession,
    *,
    organization_id: UUID,
    aggregate_type: str,
    aggregate_id: UUID,
    event_type: str,
    payload: dict[str, Any],
) -> OutboxEventModel:
    correlation_id = structlog.contextvars.get_contextvars().get("request_id")
    event_payload = dict(payload)
    if correlation_id:
        event_payload.setdefault("correlationId", correlation_id)
    model = OutboxEventModel(
        organization_id=organization_id,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        event_type=event_type,
        payload=event_payload,
        status=OutboxStatus.PENDING.value,
        available_at=datetime.now(UTC),
        attempts=0,
        max_attempts=get_settings().outbox_max_attempts,
    )
    session.add(model)
    return model


class SqlAlchemyOutboxRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _event(model: OutboxEventModel) -> OutboxEvent:
        return OutboxEvent(
            id=model.id,
            organization_id=model.organization_id,
            aggregate_type=model.aggregate_type,
            aggregate_id=model.aggregate_id,
            event_type=model.event_type,
            payload=dict(model.payload),
            status=OutboxStatus(model.status),
            available_at=model.available_at,
            claimed_at=model.claimed_at,
            completed_at=model.completed_at,
            attempts=model.attempts,
            max_attempts=model.max_attempts,
            last_error=model.last_error,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    async def list_events(
        self,
        organization_id: UUID,
        *,
        status: OutboxStatus | None,
        event_type: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[OutboxEvent], int]:
        filters: list[ColumnElement[bool]] = [OutboxEventModel.organization_id == organization_id]
        if status:
            filters.append(OutboxEventModel.status == status.value)
        if event_type:
            filters.append(OutboxEventModel.event_type == event_type)
        total = await self._session.scalar(
            select(func.count()).select_from(OutboxEventModel).where(*filters)
        )
        models = (
            await self._session.scalars(
                select(OutboxEventModel)
                .where(*filters)
                .order_by(OutboxEventModel.created_at.desc(), OutboxEventModel.id)
                .offset(offset)
                .limit(limit)
            )
        ).all()
        return [self._event(model) for model in models], int(total or 0)

    async def get_event(self, organization_id: UUID, event_id: UUID) -> OutboxEvent | None:
        model = await self._session.scalar(
            select(OutboxEventModel).where(
                OutboxEventModel.organization_id == organization_id,
                OutboxEventModel.id == event_id,
            )
        )
        return self._event(model) if model else None

    async def retry_event(
        self, organization_id: UUID, event_id: UUID, now: datetime
    ) -> OutboxEvent | None:
        result = await self._session.execute(
            update(OutboxEventModel)
            .where(
                OutboxEventModel.organization_id == organization_id,
                OutboxEventModel.id == event_id,
                OutboxEventModel.status.in_(
                    [OutboxStatus.FAILED.value, OutboxStatus.DEAD_LETTER.value]
                ),
            )
            .values(
                status=OutboxStatus.PENDING.value,
                available_at=now,
                claimed_at=None,
                completed_at=None,
                attempts=0,
                last_error=None,
                updated_at=now,
            )
        )
        if result.rowcount == 0:
            await self._session.rollback()
            return None
        await self._session.commit()
        return await self.get_event(organization_id, event_id)

    async def claim_events(
        self, *, batch_size: int, now: datetime, lease_timeout: timedelta
    ) -> list[OutboxEvent]:
        lease_expired_at = now - lease_timeout
        statement = (
            select(OutboxEventModel)
            .where(
                OutboxEventModel.attempts < OutboxEventModel.max_attempts,
                or_(
                    (
                        OutboxEventModel.status.in_(
                            [OutboxStatus.PENDING.value, OutboxStatus.FAILED.value]
                        )
                        & (OutboxEventModel.available_at <= now)
                    ),
                    (
                        (OutboxEventModel.status == OutboxStatus.PROCESSING.value)
                        & (OutboxEventModel.claimed_at <= lease_expired_at)
                    ),
                ),
            )
            .order_by(OutboxEventModel.available_at, OutboxEventModel.created_at)
            .with_for_update(skip_locked=True)
            .limit(batch_size)
        )
        models = (await self._session.scalars(statement)).all()
        for model in models:
            model.status = OutboxStatus.PROCESSING.value
            model.claimed_at = now
            model.attempts += 1
            model.updated_at = now
        await self._session.commit()
        return [self._event(model) for model in models]

    @staticmethod
    def _ownership_predicates(events: list[OutboxEvent]) -> list[ColumnElement[bool]]:
        return [
            (OutboxEventModel.id == event.id)
            & (OutboxEventModel.claimed_at == event.claimed_at)
            & (OutboxEventModel.attempts == event.attempts)
            for event in events
            if event.claimed_at is not None
        ]

    async def renew_leases(self, events: list[OutboxEvent], now: datetime) -> list[OutboxEvent]:
        predicates = self._ownership_predicates(events)
        if not predicates:
            return []
        renewed_ids = set(
            (
                await self._session.scalars(
                    update(OutboxEventModel)
                    .where(
                        OutboxEventModel.status == OutboxStatus.PROCESSING.value,
                        or_(*predicates),
                    )
                    .values(claimed_at=now, updated_at=now)
                    .returning(OutboxEventModel.id)
                )
            ).all()
        )
        await self._session.commit()
        return [
            replace(event, claimed_at=now, updated_at=now)
            for event in events
            if event.id in renewed_ids
        ]

    async def release_events(self, events: list[OutboxEvent], now: datetime) -> int:
        predicates = self._ownership_predicates(events)
        if not predicates:
            return 0
        result = await self._session.execute(
            update(OutboxEventModel)
            .where(
                OutboxEventModel.status == OutboxStatus.PROCESSING.value,
                or_(*predicates),
            )
            .values(
                status=case(
                    (OutboxEventModel.last_error.is_not(None), OutboxStatus.FAILED.value),
                    else_=OutboxStatus.PENDING.value,
                ),
                claimed_at=None,
                attempts=case(
                    (OutboxEventModel.attempts > 0, OutboxEventModel.attempts - 1),
                    else_=0,
                ),
                updated_at=now,
            )
        )
        await self._session.commit()
        return int(result.rowcount or 0)

    async def mark_completed(
        self,
        event_id: UUID,
        completed_at: datetime,
        *,
        claimed_at: datetime | None = None,
        attempts: int | None = None,
    ) -> bool:
        filters: list[ColumnElement[bool]] = [
            OutboxEventModel.id == event_id,
            OutboxEventModel.status == OutboxStatus.PROCESSING.value,
        ]
        if claimed_at is not None:
            filters.append(OutboxEventModel.claimed_at == claimed_at)
        if attempts is not None:
            filters.append(OutboxEventModel.attempts == attempts)
        result = await self._session.execute(
            update(OutboxEventModel)
            .where(*filters)
            .values(
                status=OutboxStatus.COMPLETED.value,
                completed_at=completed_at,
                claimed_at=None,
                last_error=None,
                updated_at=completed_at,
            )
        )
        if not result.rowcount:
            await self._session.rollback()
            return False
        await self._session.commit()
        return result.rowcount == 1

    async def mark_failed(
        self, event: OutboxEvent, error: str, available_at: datetime, failed_at: datetime
    ) -> OutboxStatus | None:
        status = (
            OutboxStatus.DEAD_LETTER
            if event.attempts >= event.max_attempts
            else OutboxStatus.FAILED
        )
        filters: list[ColumnElement[bool]] = [
            OutboxEventModel.id == event.id,
            OutboxEventModel.status == OutboxStatus.PROCESSING.value,
            OutboxEventModel.attempts == event.attempts,
        ]
        if event.claimed_at is not None:
            filters.append(OutboxEventModel.claimed_at == event.claimed_at)
        result = await self._session.execute(
            update(OutboxEventModel)
            .where(*filters)
            .values(
                status=status.value,
                available_at=available_at,
                claimed_at=None,
                last_error=error[:4000],
                updated_at=failed_at,
            )
        )
        if not result.rowcount:
            await self._session.rollback()
            return None
        await self._session.commit()
        return status
