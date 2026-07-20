from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from signalops.infrastructure.database.session import close_database
from signalops.infrastructure.logging import configure_logging
from signalops.infrastructure.settings import get_settings
from signalops.interfaces.api.dependencies import close_dependencies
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

settings = get_settings()
configure_logging(settings.log_level)
logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    logger.info("api_started", environment=settings.environment)
    yield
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
