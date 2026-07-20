from __future__ import annotations

from uuid import uuid4

import pytest

from signalops.domain.identity import AuthorizationError, Principal, Role
from signalops.infrastructure.rate_limits import (
    DemoRateLimiter,
    RateLimitExceeded,
    RateLimitUnavailable,
)
from signalops.infrastructure.settings import Settings
from signalops.interfaces import remote_demo_reset
from signalops.interfaces.api import dependencies


def demo_settings(**changes: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "environment": "demo",
        "demo_mode": True,
        "demo_user_email": "demo@incidentloom.app",
        "demo_user_role": "responder",
        "demo_user_password": "portfolio-password",
        "demo_reset_secret": "r" * 32,
        "demo_reset_authorization": "r" * 32,
        "demo_reset_guard": "incidentloom-public-demo-v1",
        "demo_database_name": "incidentloom_demo",
        "database_url": "postgresql+asyncpg://user:pass@db.example/incidentloom_demo?ssl=require",
        "access_token_secret": "x" * 32,
        "cookie_secure": True,
        "cookie_samesite": "none",
        "cors_origins": ["https://app.incidentloom.example"],
    }
    values.update(changes)
    return Settings(**values)  # type: ignore[arg-type]


def demo_principal() -> Principal:
    return Principal(
        uuid4(),
        uuid4(),
        uuid4(),
        "demo@incidentloom.app",
        "Demo Responder",
        "Demo Workspace",
        "incidentloom-demo",
        Role.RESPONDER,
    )


def test_live_ai_generation_is_disabled_for_shared_demo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dependencies, "get_settings", demo_settings)
    with pytest.raises(AuthorizationError, match="disabled"):
        dependencies.require_demo_ai_generation_enabled(demo_principal())


def test_remote_reset_accepts_only_complete_matching_guards(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(remote_demo_reset, "get_settings", demo_settings)
    remote_demo_reset.validate_reset_guards()


def test_remote_reset_rejects_bad_scheduler_authorization(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        remote_demo_reset,
        "get_settings",
        lambda: demo_settings(demo_reset_authorization="wrong"),
    )
    with pytest.raises(RuntimeError, match="authorization failed"):
        remote_demo_reset.validate_reset_guards()


class FakeRedis:
    def __init__(self) -> None:
        self.value = 0

    async def get(self, _key: str) -> int:
        return self.value

    async def incr(self, _key: str) -> int:
        self.value += 1
        return self.value

    async def expire(self, _key: str, _seconds: int) -> bool:
        return True


async def test_demo_rate_limit_is_bounded() -> None:
    redis = FakeRedis()
    limiter = DemoRateLimiter(redis, demo_settings())  # type: ignore[arg-type]
    await limiter.consume("search", "demo-user", 1)
    with pytest.raises(RateLimitExceeded):
        await limiter.consume("search", "demo-user", 1)


async def test_demo_rate_limit_fails_closed_when_redis_is_unavailable() -> None:
    class FailingRedis(FakeRedis):
        async def get(self, _key: str) -> int:
            raise ConnectionError("unavailable")

    limiter = DemoRateLimiter(FailingRedis(), demo_settings())  # type: ignore[arg-type]
    with pytest.raises(RateLimitUnavailable):
        await limiter.ensure_available("login-failure", "demo-user", 1)
