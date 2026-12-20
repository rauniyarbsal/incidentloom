from __future__ import annotations

import random
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

import structlog

from signalops.application.outbox_ports import OutboxRepository
from signalops.domain.outbox import OutboxEvent

OutboxHandler = Callable[[OutboxEvent], Awaitable[None]]


class OutboxProcessor:
    def __init__(
        self,
        repository: OutboxRepository,
        handlers: dict[str, OutboxHandler],
        *,
        batch_size: int,
        lease_timeout: timedelta,
        base_backoff_seconds: float,
        jitter: Callable[[], float] = random.random,
        should_stop: Callable[[], bool] | None = None,
    ) -> None:
        self._repository = repository
        self._handlers = handlers
        self._batch_size = batch_size
        self._lease_timeout = lease_timeout
        self._base_backoff_seconds = base_backoff_seconds
        self._jitter = jitter
        self._should_stop = should_stop
        self._logger = structlog.get_logger()

    async def process_batch(self) -> int:
        now = datetime.now(UTC)
        events = await self._repository.claim_events(
            batch_size=self._batch_size, now=now, lease_timeout=self._lease_timeout
        )
        if not events:
            return 0
        pending = list(events)
        processed = 0
        while pending:
            if self._should_stop and self._should_stop():
                await self._repository.release_events(pending, datetime.now(UTC))
                break
            if processed > 0:
                pending = await self._repository.renew_leases(pending, datetime.now(UTC))
                if not pending:
                    break
            event = pending[0]
            await self._process(event)
            processed += 1
            pending = pending[1:]
        return processed

    async def _process(self, event: OutboxEvent) -> None:
        log = self._logger.bind(
            event_id=str(event.id),
            event_type=event.event_type,
            organization_id=str(event.organization_id),
            attempt=event.attempts,
            correlation_id=event.payload.get("correlationId", str(event.id)),
            queue_age_ms=max(
                0, round((datetime.now(UTC) - event.created_at).total_seconds() * 1000, 2)
            ),
        )
        started = time.perf_counter()
        try:
            handler = self._handlers[event.event_type]
            await handler(event)
            completed = await self._repository.mark_completed(
                event.id,
                datetime.now(UTC),
                claimed_at=event.claimed_at,
                attempts=event.attempts,
            )
            if not completed:
                log.warning(
                    "outbox_event_completion_skipped_stale",
                    processing_duration_ms=round((time.perf_counter() - started) * 1000, 2),
                )
                return
            log.info(
                "outbox_event_completed",
                processing_duration_ms=round((time.perf_counter() - started) * 1000, 2),
            )
        except Exception as exc:
            failed_at = datetime.now(UTC)
            delay = self._base_backoff_seconds * (2 ** max(event.attempts - 1, 0))
            delay += delay * 0.25 * self._jitter()
            status = await self._repository.mark_failed(
                event,
                f"{type(exc).__name__}: {exc}",
                failed_at + timedelta(seconds=delay),
                failed_at,
            )
            if status is None:
                log.warning(
                    "outbox_event_failure_skipped_stale",
                    error_type=type(exc).__name__,
                    processing_duration_ms=round((time.perf_counter() - started) * 1000, 2),
                )
                return
            log.error(
                "outbox_event_failed",
                status=status.value,
                error_type=type(exc).__name__,
                processing_duration_ms=round((time.perf_counter() - started) * 1000, 2),
            )


async def audit_logging_handler(event: OutboxEvent) -> None:
    # This handler is intentionally side-effect free and therefore safe to repeat.
    structlog.get_logger().info(
        "outbox_event_processed",
        event_id=str(event.id),
        event_type=event.event_type,
        aggregate_type=event.aggregate_type,
        aggregate_id=str(event.aggregate_id),
        payload_keys=sorted(event.payload),
    )
