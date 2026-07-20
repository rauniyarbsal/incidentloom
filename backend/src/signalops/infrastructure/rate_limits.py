from __future__ import annotations

from hashlib import sha256

import structlog
from redis.asyncio import Redis

from signalops.infrastructure.settings import Settings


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

    async def consume(self, category: str, identity: str, limit: int) -> None:
        if not self._settings.demo_mode:
            return
        key = self._key(category, identity)
        try:
            value = await self._redis.incr(key)
            if value == 1:
                await self._redis.expire(key, self._settings.rate_limit_window_seconds)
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
