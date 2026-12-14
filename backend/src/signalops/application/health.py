from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Literal

import httpx
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


@dataclass(frozen=True, slots=True)
class DependencyStatus:
    name: str
    status: Literal["up", "down"]
    latency_ms: float
    detail: str | None = None


class HealthService:
    def __init__(
        self,
        engine: AsyncEngine,
        redis: Redis,
        qdrant_url: str,
        timeout_seconds: float,
        qdrant_api_key: str | None = None,
        qdrant_transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._engine = engine
        self._redis = redis
        self._qdrant_url = qdrant_url.rstrip("/")
        self._timeout = timeout_seconds
        self._qdrant_api_key = qdrant_api_key or None
        self._qdrant_transport = qdrant_transport

    async def check_dependencies(self) -> list[DependencyStatus]:
        results = await asyncio.gather(
            self._check_postgres(), self._check_redis(), self._check_qdrant()
        )
        return list(results)

    async def _measure(self, name: str, check: object) -> DependencyStatus:
        loop = asyncio.get_running_loop()
        started = loop.time()
        try:
            await asyncio.wait_for(check, timeout=self._timeout)  # type: ignore[arg-type]
            return DependencyStatus(name, "up", round((loop.time() - started) * 1000, 2))
        except Exception as exc:
            return DependencyStatus(
                name,
                "down",
                round((loop.time() - started) * 1000, 2),
                type(exc).__name__,
            )

    async def _postgres_probe(self) -> None:
        async with self._engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def _redis_probe(self) -> None:
        await self._redis.ping()

    async def _qdrant_probe(self) -> None:
        headers = {"api-key": self._qdrant_api_key} if self._qdrant_api_key else None
        async with httpx.AsyncClient(
            timeout=self._timeout,
            transport=self._qdrant_transport,
            headers=headers,
        ) as client:
            response = await client.get(f"{self._qdrant_url}/readyz")
            response.raise_for_status()

    async def _check_postgres(self) -> DependencyStatus:
        return await self._measure("postgres", self._postgres_probe())

    async def _check_redis(self) -> DependencyStatus:
        return await self._measure("redis", self._redis_probe())

    async def _check_qdrant(self) -> DependencyStatus:
        return await self._measure("qdrant", self._qdrant_probe())
