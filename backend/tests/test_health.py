from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import status
from httpx import AsyncClient
from pydantic import AnyHttpUrl, SecretStr

from signalops.application.health import DependencyStatus, HealthService
from signalops.infrastructure.settings import Settings
from signalops.interfaces.api import dependencies
from signalops.interfaces.api.dependencies import get_health_service
from signalops.interfaces.api.main import app


class _FakeConnection:
    async def execute(self, _statement: object) -> None:
        return None


class _FakeEngine:
    @asynccontextmanager
    async def connect(self):  # type: ignore[no-untyped-def]
        yield _FakeConnection()


class _FakeRedis:
    async def ping(self) -> bool:
        return True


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


async def test_qdrant_probe_sends_configured_api_key_and_reports_up() -> None:
    captured_headers: list[httpx.Headers] = []
    captured_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_headers.append(request.headers)
        captured_paths.append(request.url.path)
        return httpx.Response(200, text="all shards are ready")

    service = HealthService(
        engine=_FakeEngine(),  # type: ignore[arg-type]
        redis=_FakeRedis(),  # type: ignore[arg-type]
        qdrant_url="https://qdrant.example.invalid/",
        timeout_seconds=2.0,
        qdrant_api_key="test-qdrant-secret",
        qdrant_transport=httpx.MockTransport(handler),
    )

    dependencies_status = await service.check_dependencies()
    qdrant = next(item for item in dependencies_status if item.name == "qdrant")

    assert qdrant.status == "up"
    assert qdrant.detail is None
    assert captured_paths == ["/readyz"]
    assert captured_headers[0].get("api-key") == "test-qdrant-secret"


async def test_qdrant_probe_omits_api_key_header_when_unconfigured() -> None:
    captured_headers: list[httpx.Headers] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_headers.append(request.headers)
        return httpx.Response(200, text="all shards are ready")

    service = HealthService(
        engine=_FakeEngine(),  # type: ignore[arg-type]
        redis=_FakeRedis(),  # type: ignore[arg-type]
        qdrant_url="http://qdrant:6333",
        timeout_seconds=2.0,
        qdrant_transport=httpx.MockTransport(handler),
    )

    dependencies_status = await service.check_dependencies()
    qdrant = next(item for item in dependencies_status if item.name == "qdrant")

    assert qdrant.status == "up"
    assert "api-key" not in captured_headers[0]


async def test_qdrant_probe_reports_http_403_as_down_without_exposing_secret(
    client: AsyncClient,
) -> None:
    secret_key = "super-secret-qdrant-key-value"

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"error": "forbidden"})

    service = HealthService(
        engine=_FakeEngine(),  # type: ignore[arg-type]
        redis=_FakeRedis(),  # type: ignore[arg-type]
        qdrant_url="https://qdrant.example.invalid",
        timeout_seconds=2.0,
        qdrant_api_key=secret_key,
        qdrant_transport=httpx.MockTransport(handler),
    )

    app.dependency_overrides[get_health_service] = lambda: service
    try:
        ready = await client.get("/api/v1/health/ready")
        deps = await client.get("/api/v1/health/dependencies")
    finally:
        app.dependency_overrides.clear()

    assert ready.status_code == status.HTTP_200_OK
    assert deps.status_code == status.HTTP_200_OK
    for payload in (ready.json(), deps.json()):
        qdrant = next(item for item in payload["dependencies"] if item["name"] == "qdrant")
        assert qdrant["status"] == "down"
        assert qdrant["detail"] == "HTTPStatusError"
        assert secret_key not in str(payload)


async def test_qdrant_probe_preserves_transport_failure_degradation_without_secret(
    client: AsyncClient,
) -> None:
    secret_key = "super-secret-qdrant-key-value"

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"connection failed for {secret_key}", request=request)

    service = HealthService(
        engine=_FakeEngine(),  # type: ignore[arg-type]
        redis=_FakeRedis(),  # type: ignore[arg-type]
        qdrant_url="https://qdrant.example.invalid",
        timeout_seconds=2.0,
        qdrant_api_key=secret_key,
        qdrant_transport=httpx.MockTransport(handler),
    )

    app.dependency_overrides[get_health_service] = lambda: service
    try:
        response = await client.get("/api/v1/health/dependencies")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == status.HTTP_200_OK
    payload = response.json()
    qdrant = next(item for item in payload["dependencies"] if item["name"] == "qdrant")
    assert qdrant["status"] == "down"
    assert qdrant["detail"] == "ConnectError"
    assert secret_key not in response.text


def test_get_health_service_wires_configured_qdrant_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        dependencies,
        "get_settings",
        lambda: Settings(
            _env_file=None,  # type: ignore[call-arg]
            qdrant_url=AnyHttpUrl("https://qdrant.example.invalid"),
            qdrant_api_key=SecretStr("wired-qdrant-secret"),
        ),
    )

    service = get_health_service()
    assert service._qdrant_api_key == "wired-qdrant-secret"
    assert service._qdrant_url == "https://qdrant.example.invalid"


def test_get_health_service_leaves_qdrant_api_key_unset_when_absent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        dependencies,
        "get_settings",
        lambda: Settings(
            _env_file=None,  # type: ignore[call-arg]
            qdrant_url=AnyHttpUrl("http://qdrant:6333"),
            qdrant_api_key=None,
        ),
    )

    service = get_health_service()
    assert service._qdrant_api_key is None
