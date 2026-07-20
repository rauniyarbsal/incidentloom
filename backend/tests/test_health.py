from unittest.mock import AsyncMock

from fastapi import status
from httpx import AsyncClient

from signalops.application.health import DependencyStatus
from signalops.interfaces.api.dependencies import get_health_service
from signalops.interfaces.api.main import app


async def test_liveness_returns_request_id(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health/live")

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["status"] == "ok"
    assert response.headers["x-request-id"]


async def test_readiness_reports_dependencies(client: AsyncClient) -> None:
    health = AsyncMock()
    health.check_dependencies.return_value = [
        DependencyStatus("postgres", "up", 1.0),
        DependencyStatus("redis", "up", 1.0),
        DependencyStatus("qdrant", "up", 1.0),
    ]
    app.dependency_overrides[get_health_service] = lambda: health
    try:
        response = await client.get("/api/v1/health/ready")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["dependencies"][0]["latencyMs"] == 1.0


async def test_readiness_is_unavailable_when_dependency_is_down(client: AsyncClient) -> None:
    health = AsyncMock()
    health.check_dependencies.return_value = [
        DependencyStatus("postgres", "down", 1.0, "TimeoutError")
    ]
    app.dependency_overrides[get_health_service] = lambda: health
    try:
        response = await client.get("/api/v1/health/ready")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json()["status"] == "degraded"


async def test_qdrant_outage_does_not_fail_application_readiness(client: AsyncClient) -> None:
    health = AsyncMock()
    health.check_dependencies.return_value = [
        DependencyStatus("postgres", "up", 1.0),
        DependencyStatus("redis", "up", 1.0),
        DependencyStatus("qdrant", "down", 1.0, "ConnectError"),
    ]
    app.dependency_overrides[get_health_service] = lambda: health
    try:
        response = await client.get("/api/v1/health/ready")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["status"] == "ok"
    assert response.json()["dependencies"][2]["status"] == "down"
