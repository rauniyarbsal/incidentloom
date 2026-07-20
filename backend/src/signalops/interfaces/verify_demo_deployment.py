from __future__ import annotations

import asyncio

import httpx
import structlog

from signalops.infrastructure.logging import configure_logging
from signalops.infrastructure.settings import get_settings
from signalops.interfaces.demo_verify import PRIMARY_TITLE


async def verify_deployment() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    if not settings.deployed_api_url or not settings.deployed_frontend_url:
        raise RuntimeError(
            "SIGNALOPS_DEPLOYED_API_URL and SIGNALOPS_DEPLOYED_FRONTEND_URL are required"
        )
    if not settings.demo_user_password:
        raise RuntimeError("SIGNALOPS_DEMO_USER_PASSWORD is required")
    api = str(settings.deployed_api_url).rstrip("/")
    frontend = str(settings.deployed_frontend_url).rstrip("/")
    if not api.endswith("/api/v1"):
        raise RuntimeError("SIGNALOPS_DEPLOYED_API_URL must end with /api/v1")
    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
        for url in (f"{api}/health/live", f"{api}/health/ready", f"{frontend}/api/health"):
            response = await client.get(url)
            response.raise_for_status()
        login = await client.post(
            f"{api}/auth/login",
            json={
                "email": settings.demo_user_email,
                "password": settings.demo_user_password.get_secret_value(),
            },
        )
        login.raise_for_status()
        login_data = login.json()
        if login_data["user"]["role"] != "responder":
            raise RuntimeError("Deployed demo identity is not a responder")
        headers = {"Authorization": f"Bearer {login_data['accessToken']}"}
        me = await client.get(f"{api}/me", headers=headers)
        me.raise_for_status()
        incidents = await client.get(f"{api}/incidents", headers=headers)
        incidents.raise_for_status()
        incident_items = incidents.json()["items"]
        canonical = next((item for item in incident_items if item["title"] == PRIMARY_TITLE), None)
        if canonical is None:
            raise RuntimeError("Canonical demo incident is missing")
        for path in ("services", "runbooks?status=published", "search?q=rollback&mode=keyword"):
            response = await client.get(f"{api}/{path}", headers=headers)
            response.raise_for_status()
        semantic = await client.get(
            f"{api}/search?q=rollback&mode=semantic&fallback=false", headers=headers
        )
        semantic.raise_for_status()
        if semantic.json().get("retrievalMode") != "semantic":
            raise RuntimeError("Semantic retrieval did not use the semantic index")
        artifacts = await client.get(
            f"{api}/incidents/{canonical['id']}/artifacts", headers=headers
        )
        artifacts.raise_for_status()
        if not artifacts.json() or not artifacts.json()[0].get("acceptedGenerationId"):
            raise RuntimeError("Accepted canonical AI briefing artifact is missing")
        for path in ("operations/outbox", "operations/semantic-index"):
            response = await client.get(f"{api}/{path}", headers=headers)
            if response.status_code != 403:
                raise RuntimeError(f"Admin API /{path} did not reject the demo responder")
        signup = await client.post(f"{api}/auth/signup", json={})
        if signup.status_code != 404:
            raise RuntimeError("Public signup endpoint unexpectedly exists")
    structlog.get_logger().info(
        "demo_deployment_verified",
        api_url=api,
        frontend_url=frontend,
        canonical_incident_id=canonical["id"],
    )


if __name__ == "__main__":
    asyncio.run(verify_deployment())
