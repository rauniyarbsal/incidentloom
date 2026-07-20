from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from httpx import AsyncClient

from signalops.application.authentication import SessionTokens
from signalops.domain.identity import Principal, Role
from signalops.interfaces.api.dependencies import (
    get_authentication_service,
    get_current_principal,
)
from signalops.interfaces.api.main import app


def principal(role: Role = Role.ADMIN) -> Principal:
    return Principal(
        user_id=UUID("10000000-0000-0000-0000-000000000001"),
        organization_id=UUID("20000000-0000-0000-0000-000000000001"),
        membership_id=UUID("30000000-0000-0000-0000-000000000001"),
        email="admin@incidentloom.local",
        display_name="Local Administrator",
        organization_name="IncidentLoom Local",
        organization_slug="incidentloom-local",
        role=role,
    )


def session_tokens() -> SessionTokens:
    return SessionTokens(
        access_token="signed-access-token",
        access_expires_in=600,
        refresh_token=f"{uuid4()}.opaque-refresh-secret",
        refresh_expires_at=datetime.now(UTC) + timedelta(days=14),
        principal=principal(),
    )


class FakeAuthenticationService:
    def __init__(self) -> None:
        self.tokens = session_tokens()
        self.logged_out = False

    async def login(self, *_args: object) -> SessionTokens:
        return self.tokens

    async def refresh(self, refresh_token: str, *_args: object) -> SessionTokens:
        assert refresh_token == self.tokens.refresh_token
        self.tokens = session_tokens()
        return self.tokens

    async def logout(self, refresh_token: str) -> None:
        assert refresh_token
        self.logged_out = True


async def test_login_refresh_and_logout_rotate_cookie(client: AsyncClient) -> None:
    authentication = FakeAuthenticationService()
    app.dependency_overrides[get_authentication_service] = lambda: authentication
    try:
        login = await client.post(
            "/api/v1/auth/login",
            json={"email": "admin@incidentloom.local", "password": "ChangeMe123!"},
        )
        assert login.status_code == 200
        assert login.json()["accessToken"] == "signed-access-token"
        assert "HttpOnly" in login.headers["set-cookie"]

        csrf = login.json()["csrfToken"]
        refresh = await client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf})
        assert refresh.status_code == 200
        assert refresh.json()["csrfToken"] != csrf

        logout = await client.post(
            "/api/v1/auth/logout",
            headers={"X-CSRF-Token": refresh.json()["csrfToken"]},
        )
        assert logout.status_code == 204
        assert authentication.logged_out
    finally:
        app.dependency_overrides.clear()


async def test_refresh_rejects_missing_csrf(client: AsyncClient) -> None:
    response = await client.post("/api/v1/auth/refresh")
    assert response.status_code == 403
    assert response.json()["code"] == "csrf_failed"


async def test_csrf_bootstrap_supports_cross_origin_refresh(client: AsyncClient) -> None:
    response = await client.get("/api/v1/auth/csrf")
    assert response.status_code == 200
    assert response.json()["csrfToken"]
    assert "signalops_csrf" in response.headers["set-cookie"]


async def test_current_user_requires_authentication(client: AsyncClient) -> None:
    response = await client.get("/api/v1/me")
    assert response.status_code == 401


async def test_current_user_returns_tenant_and_capabilities(client: AsyncClient) -> None:
    app.dependency_overrides[get_current_principal] = principal
    try:
        response = await client.get("/api/v1/me")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.json()["organization"]["slug"] == "incidentloom-local"
    assert "manage:organization" in response.json()["capabilities"]


async def test_admin_route_enforces_role(client: AsyncClient) -> None:
    app.dependency_overrides[get_current_principal] = lambda: principal(Role.VIEWER)
    try:
        denied = await client.get("/api/v1/protected/admin")
        allowed = await client.get("/api/v1/protected")
    finally:
        app.dependency_overrides.clear()
    assert denied.status_code == 403
    assert allowed.status_code == 200
