from __future__ import annotations

import time
from collections.abc import Awaitable
from hashlib import sha256
from typing import Any, cast
from uuid import UUID

import structlog
from redis.asyncio import Redis

from signalops.domain.search import (
    SemanticRetrievalUnavailableError,
    SemanticSearchQuotaExceededError,
)
from signalops.domain.semantic import EmbeddingProviderUnavailableError, EmbeddingQuotaExceededError
from signalops.infrastructure.settings import Settings

_SEMANTIC_QUOTA_LUA = """
local m_key = KEYS[1]
local d_key = KEYS[2]
local m_limit = tonumber(ARGV[1])
local d_limit = tonumber(ARGV[2])
local m_ttl = tonumber(ARGV[3])
local d_ttl = tonumber(ARGV[4])
local m_cur = tonumber(redis.call("GET", m_key) or "0")
local d_cur = tonumber(redis.call("GET", d_key) or "0")
if m_cur + 1 > m_limit then
    return {0, 1}
end
if d_cur + 1 > d_limit then
    return {0, 2}
end
local m_new = redis.call("INCR", m_key)
if m_new == 1 then
    redis.call("EXPIRE", m_key, m_ttl)
end
local d_new = redis.call("INCR", d_key)
if d_new == 1 then
    redis.call("EXPIRE", d_key, d_ttl)
end
return {1, 0}
"""

_EMBEDDING_BUDGET_LUA = """
local rpd_key = KEYS[1]
local rpm_key = KEYS[2]
local tpm_key = KEYS[3]
local rpd_limit = tonumber(ARGV[1])
local rpm_limit = tonumber(ARGV[2])
local tpm_limit = tonumber(ARGV[3])
local reqs = tonumber(ARGV[4])
local tokens = tonumber(ARGV[5])
local rpd_ttl = tonumber(ARGV[6])
local min_ttl = tonumber(ARGV[7])
local rpd_cur = tonumber(redis.call("GET", rpd_key) or "0")
local rpm_cur = tonumber(redis.call("GET", rpm_key) or "0")
local tpm_cur = tonumber(redis.call("GET", tpm_key) or "0")
if rpd_cur + reqs > rpd_limit then
    return {0, 1}
end
if rpm_cur + reqs > rpm_limit then
    return {0, 2}
end
if tpm_cur + tokens > tpm_limit then
    return {0, 3}
end
local rpd_new = redis.call("INCRBY", rpd_key, reqs)
if rpd_new <= reqs then
    redis.call("EXPIRE", rpd_key, rpd_ttl)
end
local rpm_new = redis.call("INCRBY", rpm_key, reqs)
if rpm_new <= reqs then
    redis.call("EXPIRE", rpm_key, min_ttl)
end
local tpm_new = redis.call("INCRBY", tpm_key, tokens)
if tpm_new <= tokens then
    redis.call("EXPIRE", tpm_key, min_ttl)
end
return {1, 0}
"""


class RateLimitExceeded(Exception):
    """A public-demo action exceeded its bounded request budget."""


class RateLimitUnavailable(Exception):
    """The public-demo safety budget cannot currently be enforced."""


class DemoRateLimiter:
    def __init__(self, redis: Redis, settings: Settings) -> None:
        self._redis = redis
        self._settings = settings

    @staticmethod
    def opaque(value: str) -> str:
        return sha256(value.strip().lower().encode()).hexdigest()[:24]

    async def ensure_available(self, category: str, identity: str, limit: int) -> None:
        if not self._settings.demo_mode:
            return
        key = self._key(category, identity)
        try:
            current = int(await self._redis.get(key) or 0)
        except Exception as exc:
            structlog.get_logger().warning(
                "demo_rate_limit_unavailable", category=category, error_type=type(exc).__name__
            )
            raise RateLimitUnavailable(
                "The demo safety service is temporarily unavailable; try again later"
            ) from exc
        if current >= limit:
            raise RateLimitExceeded("Too many requests. Try again after the rate-limit window.")

    async def consume(
        self, category: str, identity: str, limit: int, *, window_seconds: int | None = None
    ) -> None:
        if not self._settings.demo_mode:
            return
        ttl = window_seconds or self._settings.rate_limit_window_seconds
        key = self._key(category, identity)
        try:
            value = await self._redis.incr(key)
            if value == 1:
                await self._redis.expire(key, ttl)
        except Exception as exc:
            structlog.get_logger().warning(
                "demo_rate_limit_unavailable", category=category, error_type=type(exc).__name__
            )
            raise RateLimitUnavailable(
                "The demo safety service is temporarily unavailable; try again later"
            ) from exc
        if value > limit:
            raise RateLimitExceeded("Too many requests. Try again after the rate-limit window.")

    def _key(self, category: str, identity: str) -> str:
        return f"incidentloom:demo-rate:{category}:{self.opaque(identity)}"


class RedisSemanticSearchQuota:
    """Per-principal minute and daily rate guard for interactive semantic search."""

    def __init__(self, redis: Redis, settings: Settings) -> None:
        self._redis = redis
        self._settings = settings

    async def consume(self, organization_id: UUID, user_id: UUID) -> None:
        if not self._settings.demo_mode and self._settings.embedding_provider == "deterministic":
            return
        now = time.time()
        identity = DemoRateLimiter.opaque(f"{organization_id}:{user_id}")
        minute_bucket = int(now // 60)
        day_bucket = int(now // 86_400)
        minute_key = f"incidentloom:semantic-search:{identity}:m:{minute_bucket}"
        day_key = f"incidentloom:semantic-search:{identity}:d:{day_bucket}"
        try:
            eval_call = cast(
                Awaitable[list[Any]],
                self._redis.eval(
                    _SEMANTIC_QUOTA_LUA,
                    2,
                    minute_key,
                    day_key,
                    str(self._settings.rate_limit_semantic_search),
                    str(self._settings.rate_limit_semantic_search_daily),
                    "120",
                    "90000",
                ),
            )
            allowed, reason = await eval_call
        except Exception as exc:
            structlog.get_logger().warning(
                "semantic_search_quota_unavailable", error_type=type(exc).__name__
            )
            raise SemanticRetrievalUnavailableError(
                "Semantic search quota enforcement is temporarily unavailable"
            ) from exc

        if int(allowed) == 0:
            if int(reason) == 1:
                retry_after = max(1.0, float(60 - (int(now) % 60)))
                raise SemanticSearchQuotaExceededError(
                    "Semantic search minute rate limit exceeded.",
                    retry_after_seconds=retry_after,
                )
            retry_after = max(60.0, float(86_400 - (int(now) % 86_400)))
            raise SemanticSearchQuotaExceededError(
                "Semantic search daily quota exceeded.",
                retry_after_seconds=retry_after,
            )


class RedisEmbeddingBudgetGuard:
    """Global provider-level RPM, TPM, and RPD budget guard backed by Redis."""

    def __init__(
        self,
        redis: Redis,
        *,
        provider: str,
        rpm_limit: int,
        tpm_limit: int,
        rpd_limit: int,
    ) -> None:
        self._redis = redis
        self._provider = provider
        self._rpm_limit = rpm_limit
        self._tpm_limit = tpm_limit
        self._rpd_limit = rpd_limit

    async def authorize(self, *, estimated_tokens: int, request_count: int = 1) -> None:
        tokens = max(1, estimated_tokens)
        requests = max(1, request_count)
        if tokens > self._tpm_limit:
            raise EmbeddingQuotaExceededError(
                "Embedding request exceeds configured per-minute token budget",
                retry_after_seconds=60.0,
            )
        now = time.time()
        minute_bucket = int(now // 60)
        day_bucket = int(now // 86_400)
        rpm_key = f"incidentloom:embedding-budget:{self._provider}:rpm:{minute_bucket}"
        tpm_key = f"incidentloom:embedding-budget:{self._provider}:tpm:{minute_bucket}"
        rpd_key = f"incidentloom:embedding-budget:{self._provider}:rpd:{day_bucket}"
        try:
            eval_call = cast(
                Awaitable[list[Any]],
                self._redis.eval(
                    _EMBEDDING_BUDGET_LUA,
                    3,
                    rpd_key,
                    rpm_key,
                    tpm_key,
                    str(self._rpd_limit),
                    str(self._rpm_limit),
                    str(self._tpm_limit),
                    str(requests),
                    str(tokens),
                    "90000",
                    "120",
                ),
            )
            allowed, reason = await eval_call
        except Exception as exc:
            structlog.get_logger().warning(
                "embedding_budget_unavailable",
                provider=self._provider,
                error_type=type(exc).__name__,
            )
            raise EmbeddingProviderUnavailableError(
                "External embedding budget could not be authorized"
            ) from exc

        if int(allowed) == 0:
            if int(reason) == 1:
                raise EmbeddingQuotaExceededError(
                    "Embedding provider daily request budget exhausted",
                    retry_after_seconds=max(60.0, float(86_400 - (int(now) % 86_400))),
                )
            raise EmbeddingQuotaExceededError(
                "Embedding provider per-minute budget exhausted",
                retry_after_seconds=max(1.0, float(60 - (int(now) % 60))),
            )
