from __future__ import annotations

import asyncio
from uuid import uuid4

import pytest

from signalops.domain.ai import AIProviderUnavailableError, AIQuotaExceededError
from signalops.domain.identity import AuthorizationError, Principal, Role
from signalops.domain.search import (
    SemanticRetrievalUnavailableError,
    SemanticSearchQuotaExceededError,
)
from signalops.domain.semantic import EmbeddingProviderUnavailableError, EmbeddingQuotaExceededError
from signalops.infrastructure.rate_limits import (
    DemoRateLimiter,
    RateLimitExceeded,
    RateLimitUnavailable,
    RedisAIBudgetGuard,
    RedisAIGenerationQuota,
    RedisEmbeddingBudgetGuard,
    RedisSemanticSearchQuota,
)
from signalops.infrastructure.settings import Settings
from signalops.interfaces import deploy_check, remote_demo_reset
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
        self.counts: dict[str, int] = {}
        self.expiries: dict[str, int] = {}

    async def get(self, _key: str) -> int:
        return self.value

    async def incr(self, key: str) -> int:
        self.value += 1
        self.counts[key] = self.counts.get(key, 0) + 1
        return self.counts[key]

    async def incrby(self, key: str, amount: int) -> int:
        self.counts[key] = self.counts.get(key, 0) + amount
        return self.counts[key]

    async def expire(self, key: str, seconds: int) -> bool:
        self.expiries[key] = seconds
        return True

    async def eval(self, _script: str, numkeys: int, *args: object) -> list[int]:
        if numkeys == 2:
            m_key, d_key = str(args[0]), str(args[1])
            m_limit, d_limit = int(str(args[2])), int(str(args[3]))
            m_ttl, d_ttl = int(str(args[4])), int(str(args[5]))
            if self.counts.get(m_key, 0) + 1 > m_limit:
                return [0, 1]
            if self.counts.get(d_key, 0) + 1 > d_limit:
                return [0, 2]
            self.counts[m_key] = self.counts.get(m_key, 0) + 1
            if self.counts[m_key] == 1:
                self.expiries[m_key] = m_ttl
            self.counts[d_key] = self.counts.get(d_key, 0) + 1
            if self.counts[d_key] == 1:
                self.expiries[d_key] = d_ttl
            return [1, 0]
        if numkeys == 3:
            rpd_key, rpm_key, tpm_key = str(args[0]), str(args[1]), str(args[2])
            rpd_limit, rpm_limit, tpm_limit = (
                int(str(args[3])),
                int(str(args[4])),
                int(str(args[5])),
            )
            reqs, tokens = int(str(args[6])), int(str(args[7]))
            rpd_ttl, min_ttl = int(str(args[8])), int(str(args[9]))
            if self.counts.get(rpd_key, 0) + reqs > rpd_limit:
                return [0, 1]
            if self.counts.get(rpm_key, 0) + reqs > rpm_limit:
                return [0, 2]
            if self.counts.get(tpm_key, 0) + tokens > tpm_limit:
                return [0, 3]
            self.counts[rpd_key] = self.counts.get(rpd_key, 0) + reqs
            if self.counts[rpd_key] <= reqs:
                self.expiries[rpd_key] = rpd_ttl
            self.counts[rpm_key] = self.counts.get(rpm_key, 0) + reqs
            if self.counts[rpm_key] <= reqs:
                self.expiries[rpm_key] = min_ttl
            self.counts[tpm_key] = self.counts.get(tpm_key, 0) + tokens
            if self.counts[tpm_key] <= tokens:
                self.expiries[tpm_key] = min_ttl
            return [1, 0]
        raise AssertionError(f"Unexpected numkeys={numkeys}")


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


async def test_semantic_search_quota_and_provider_budget_fail_closed() -> None:
    redis = FakeRedis()
    settings = demo_settings(rate_limit_semantic_search=1, rate_limit_semantic_search_daily=2)
    quota = RedisSemanticSearchQuota(redis, settings)  # type: ignore[arg-type]
    org, user = uuid4(), uuid4()
    await quota.consume(org, user)
    with pytest.raises(SemanticSearchQuotaExceededError, match="minute"):
        await quota.consume(org, user)
    # Rejected minute burst must not consume daily quota
    day_counts = [v for k, v in redis.counts.items() if ":d:" in k]
    assert day_counts == [1]

    daily_settings = demo_settings(
        rate_limit_semantic_search=10, rate_limit_semantic_search_daily=1
    )
    daily_quota = RedisSemanticSearchQuota(FakeRedis(), daily_settings)  # type: ignore[arg-type]
    await daily_quota.consume(org, user)
    with pytest.raises(SemanticSearchQuotaExceededError, match="daily"):
        await daily_quota.consume(org, user)

    budget_redis = FakeRedis()
    budget = RedisEmbeddingBudgetGuard(
        budget_redis,  # type: ignore[arg-type]
        provider="gemini",
        rpm_limit=2,
        tpm_limit=200,
        rpd_limit=5,
    )
    outcomes = await asyncio.gather(
        *(budget.authorize(estimated_tokens=50, request_count=1) for _ in range(5)),
        return_exceptions=True,
    )
    assert sum(1 for item in outcomes if item is None) == 2
    assert sum(1 for item in outcomes if isinstance(item, EmbeddingQuotaExceededError)) == 3
    rpd_counts = [v for k, v in budget_redis.counts.items() if ":rpd:" in k]
    assert rpd_counts == [2]

    class BrokenRedis(FakeRedis):
        async def eval(self, _script: str, _numkeys: int, *_args: object) -> list[int]:
            raise ConnectionError("redis down")

    with pytest.raises(SemanticRetrievalUnavailableError):
        await RedisSemanticSearchQuota(BrokenRedis(), settings).consume(org, user)  # type: ignore[arg-type]
    with pytest.raises(EmbeddingProviderUnavailableError):
        await RedisEmbeddingBudgetGuard(
            BrokenRedis(),  # type: ignore[arg-type]
            provider="gemini",
            rpm_limit=10,
            tpm_limit=1000,
            rpd_limit=100,
        ).authorize(estimated_tokens=10)


async def test_ai_generation_quota_and_provider_budget_fail_closed() -> None:
    redis = FakeRedis()
    settings = demo_settings(
        ai_provider="openai",
        ai_openai_api_key="gsk_demo_secret",
        rate_limit_ai=1,
        rate_limit_ai_daily=2,
    )
    quota = RedisAIGenerationQuota(redis, settings)  # type: ignore[arg-type]
    org, user = uuid4(), uuid4()
    await quota.consume(org, user)
    with pytest.raises(AIQuotaExceededError, match="minute"):
        await quota.consume(org, user)
    # Rejected minute burst must not consume daily quota
    assert [v for k, v in redis.counts.items() if ":d:" in k] == [1]

    daily_quota = RedisAIGenerationQuota(
        FakeRedis(),  # type: ignore[arg-type]
        demo_settings(
            ai_provider="openai",
            ai_openai_api_key="gsk_demo_secret",
            rate_limit_ai=10,
            rate_limit_ai_daily=1,
        ),
    )
    await daily_quota.consume(org, user)
    with pytest.raises(AIQuotaExceededError, match="daily"):
        await daily_quota.consume(org, user)

    budget_redis = FakeRedis()
    budget = RedisAIBudgetGuard(
        budget_redis,  # type: ignore[arg-type]
        provider="openai",
        rpm_limit=5,
        tpm_limit=4500,
        rpd_limit=100,
    )
    outcomes = await asyncio.gather(
        *(budget.authorize(estimated_tokens=2000, request_count=1) for _ in range(4)),
        return_exceptions=True,
    )
    assert sum(1 for item in outcomes if item is None) == 2
    assert sum(1 for item in outcomes if isinstance(item, AIQuotaExceededError)) == 2
    assert [v for k, v in budget_redis.counts.items() if ":rpd:" in k] == [2]

    class BrokenRedis(FakeRedis):
        async def eval(self, _script: str, _numkeys: int, *_args: object) -> list[int]:
            raise ConnectionError("redis down")

    with pytest.raises(RateLimitUnavailable):
        await RedisAIGenerationQuota(BrokenRedis(), settings).consume(org, user)  # type: ignore[arg-type]
    with pytest.raises(AIProviderUnavailableError):
        await RedisAIBudgetGuard(
            BrokenRedis(),  # type: ignore[arg-type]
            provider="openai",
            rpm_limit=10,
            tpm_limit=8000,
            rpd_limit=500,
        ).authorize(estimated_tokens=1000)


def test_deploy_check_gates_live_ai_on_db_guard_credentials_and_quotas(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def managed_settings(**changes: object) -> Settings:
        base: dict[str, object] = {
            "redis_url": "rediss://default:pass@redis.example:6379/0",
            "qdrant_url": "https://qdrant.example",
            "qdrant_api_key": "qdrant-secret",
            "embedding_provider": "gemini",
            "embedding_gemini_api_key": "AIzaTestSecretValue",
            "embedding_gemini_model": "gemini-embedding-2",
            "embedding_dimensions": 768,
            "embedding_version": "gemini-embedding-2-v1-768",
            "ai_provider": "openai",
            "ai_openai_api_key": "gsk_test_secret",
            "ai_openai_model": "openai/gpt-oss-20b",
            "ai_openai_base_url": "https://api.groq.com/openai/v1",
            "ai_openai_tpm_limit": 6400,
            "rate_limit_ai": 3,
            "rate_limit_ai_daily": 25,
            "demo_allow_ai_generation": True,
            "in_process_worker_enabled": True,
        }
        base.update(changes)
        return demo_settings(**base)

    # Disabled live AI does not require the active-generation DB index probe
    monkeypatch.setattr(
        deploy_check,
        "get_settings",
        lambda: managed_settings(demo_allow_ai_generation=False, ai_provider="deterministic"),
    )
    deploy_check.check(db_guard_checker=lambda _url: False)

    # Missing index 0010 blocks enabling live generation
    monkeypatch.setattr(deploy_check, "get_settings", lambda: managed_settings())
    with pytest.raises(RuntimeError, match="uq_ai_generations_active_incident"):
        deploy_check.check(db_guard_checker=lambda _url: False)

    # External provider, credentials, and unsafe Groq TPM/quota limits fail validation
    monkeypatch.setattr(
        deploy_check,
        "get_settings",
        lambda: managed_settings().model_copy(update={"ai_provider": "deterministic"}),
    )
    with pytest.raises(RuntimeError, match="external AI provider"):
        deploy_check.check(db_guard_checker=lambda _url: True)

    monkeypatch.setattr(
        deploy_check,
        "get_settings",
        lambda: managed_settings().model_copy(update={"ai_openai_api_key": None}),
    )
    with pytest.raises(RuntimeError, match="SIGNALOPS_AI_OPENAI_API_KEY"):
        deploy_check.check(db_guard_checker=lambda _url: True)

    monkeypatch.setattr(
        deploy_check,
        "get_settings",
        lambda: managed_settings(ai_openai_tpm_limit=12000, rate_limit_ai_daily=500),
    )
    with pytest.raises(RuntimeError, match="8000 TPM"):
        deploy_check.check(db_guard_checker=lambda _url: True)

    # Valid credentials, conservative quota bounds, and confirmed 0010 constraint pass
    monkeypatch.setattr(deploy_check, "get_settings", lambda: managed_settings())
    deploy_check.check(db_guard_checker=lambda _url: True)
