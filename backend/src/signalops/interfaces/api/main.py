from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from signalops.infrastructure.database.session import close_database
from signalops.infrastructure.logging import configure_logging
from signalops.infrastructure.settings import Settings, get_settings
from signalops.interfaces.api.dependencies import close_dependencies, get_redis_client
from signalops.interfaces.api.errors import register_error_handlers
from signalops.interfaces.api.middleware import RequestBodyLimitMiddleware, RequestContextMiddleware
from signalops.interfaces.api.routes.ai import router as ai_router
from signalops.interfaces.api.routes.auth import router as auth_router
from signalops.interfaces.api.routes.health import router as health_router
from signalops.interfaces.api.routes.incidents import router as incidents_router
from signalops.interfaces.api.routes.investigation import router as investigation_router
from signalops.interfaces.api.routes.knowledge import router as knowledge_router
from signalops.interfaces.api.routes.operations import router as operations_router
from signalops.interfaces.api.routes.protected import router as protected_router
from signalops.interfaces.api.routes.search import router as search_router
from signalops.interfaces.api.routes.semantic_operations import router as semantic_operations_router
from signalops.interfaces.api.routes.service_catalog import router as service_catalog_router
from signalops.interfaces.worker import WorkerRuntime

settings = get_settings()
configure_logging(settings.log_level)
logger = structlog.get_logger()


async def _run_in_process_worker(runtime: WorkerRuntime, current_app: FastAPI) -> None:
    try:
        await runtime.run()
    except asyncio.CancelledError:
        logger.info("in_process_worker_cancelled")
        raise
    except Exception as exc:
        current_app.state.in_process_worker_error = type(exc).__name__
        logger.exception("in_process_worker_failed", error_type=type(exc).__name__)


def _build_in_process_worker(active_settings: Settings) -> WorkerRuntime:
    worker_redis = (
        get_redis_client()
        if (
            active_settings.embedding_provider == "gemini"
            or active_settings.ai_provider == "openai"
        )
        else None
    )
    return WorkerRuntime(
        active_settings,
        redis=worker_redis,
        poll_interval_seconds=active_settings.in_process_worker_poll_interval_seconds,
        batch_size=active_settings.in_process_worker_batch_size,
        close_db_on_exit=False,
    )


@asynccontextmanager
async def lifespan(current_app: FastAPI) -> AsyncIterator[None]:
    active_settings = get_settings()
    worker_runtime: WorkerRuntime | None = None
    worker_task: asyncio.Task[None] | None = None
    current_app.state.in_process_worker_error = None
    if active_settings.in_process_worker_enabled:
        worker_runtime = _build_in_process_worker(active_settings)
        worker_task = asyncio.create_task(
            _run_in_process_worker(worker_runtime, current_app),
            name="signalops-in-process-worker",
        )
        current_app.state.in_process_worker_task = worker_task
        logger.info(
            "in_process_worker_enabled",
            poll_interval_seconds=active_settings.in_process_worker_poll_interval_seconds,
            batch_size=active_settings.in_process_worker_batch_size,
        )
    else:
        current_app.state.in_process_worker_task = None
    logger.info("api_started", environment=active_settings.environment)
    try:
        yield
    finally:
        if worker_runtime is not None and worker_task is not None:
            worker_runtime.stop()
            try:
                await asyncio.wait_for(
                    worker_task, timeout=active_settings.in_process_worker_shutdown_timeout_seconds
                )
            except TimeoutError:
                logger.warning(
                    "in_process_worker_shutdown_timeout",
                    timeout_seconds=active_settings.in_process_worker_shutdown_timeout_seconds,
                )
                worker_task.cancel()
                await asyncio.gather(worker_task, return_exceptions=True)
            current_app.state.in_process_worker_task = None
        await close_dependencies()
        await close_database()
        logger.info("api_stopped")


app = FastAPI(
    title=settings.application_name,
    summary=settings.product_tagline,
    description=settings.product_description,
    version="0.1.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
    contact={"name": f"{settings.product_name} maintainers"},
    license_info={"name": "Reference implementation"},
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "If-Match",
        "X-CSRF-Token",
        "X-Request-ID",
    ],
)
app.add_middleware(RequestContextMiddleware)
app.add_middleware(RequestBodyLimitMiddleware, max_bytes=settings.max_request_body_bytes)
register_error_handlers(app)
app.include_router(health_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api/v1")
app.include_router(ai_router, prefix="/api/v1")
app.include_router(protected_router, prefix="/api/v1")
app.include_router(service_catalog_router, prefix="/api/v1")
app.include_router(incidents_router, prefix="/api/v1")
app.include_router(investigation_router, prefix="/api/v1")
app.include_router(knowledge_router, prefix="/api/v1")
app.include_router(search_router, prefix="/api/v1")
app.include_router(operations_router, prefix="/api/v1")
app.include_router(semantic_operations_router, prefix="/api/v1")
