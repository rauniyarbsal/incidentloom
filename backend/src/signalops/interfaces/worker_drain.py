from __future__ import annotations

import asyncio

import structlog

from signalops.infrastructure.logging import configure_logging
from signalops.infrastructure.settings import get_settings
from signalops.interfaces.worker import WorkerRuntime


async def drain(max_batches: int = 200) -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    runtime = WorkerRuntime(settings)
    processed = 0
    try:
        for _ in range(max_batches):
            count = await runtime._poll_once()
            processed += count
            if count == 0:
                structlog.get_logger().info("worker_drain_complete", events_processed=processed)
                return
        raise RuntimeError("Worker drain exceeded its bounded batch count")
    finally:
        await runtime.aclose()


if __name__ == "__main__":
    asyncio.run(drain())
