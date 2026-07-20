from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from signalops.application.health import HealthService
from signalops.interfaces.api.dependencies import get_health_service
from signalops.interfaces.api.schemas import DependencyResponse, HealthResponse

router = APIRouter(prefix="/health", tags=["health"])
HealthServiceDependency = Annotated[HealthService, Depends(get_health_service)]


@router.get("/live", response_model=HealthResponse)
async def liveness() -> HealthResponse:
    return HealthResponse(status="ok", service="api", version="0.1.0")


async def _dependency_health(response: Response, health_service: HealthService) -> HealthResponse:
    dependencies = await health_service.check_dependencies()
    healthy = all(item.status == "up" for item in dependencies if item.name != "qdrant")
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="ok" if healthy else "degraded",
        service="api",
        version="0.1.0",
        dependencies=[
            DependencyResponse(
                name=item.name,
                status=item.status,
                latency_ms=item.latency_ms,
                detail=item.detail,
            )
            for item in dependencies
        ],
    )


@router.get("/ready", response_model=HealthResponse)
async def readiness(
    response: Response,
    health_service: HealthServiceDependency,
) -> HealthResponse:
    return await _dependency_health(response, health_service)


@router.get("/dependencies", response_model=HealthResponse)
async def dependency_health(
    response: Response,
    health_service: HealthServiceDependency,
) -> HealthResponse:
    return await _dependency_health(response, health_service)
