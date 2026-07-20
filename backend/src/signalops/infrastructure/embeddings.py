from __future__ import annotations

import hashlib
import math
import re

import httpx

from signalops.application.semantic_ports import EmbeddingProvider
from signalops.infrastructure.settings import Settings


class DeterministicEmbeddingProvider:
    """Dependency-free local embedding projection for development and tests."""

    def __init__(self, dimensions: int, version: str) -> None:
        self._dimensions = dimensions
        self._version = version

    @property
    def dimensions(self) -> int:
        return self._dimensions

    @property
    def version(self) -> str:
        return self._version

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self._dimensions
        tokens = re.findall(r"[a-z0-9_-]+", text.lower())
        for token in tokens:
            digest = hashlib.sha256(token.encode()).digest()
            index = int.from_bytes(digest[:4], "big") % self._dimensions
            sign = 1.0 if digest[4] & 1 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]


class OpenAIEmbeddingProvider:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        dimensions: int,
        version: str,
        base_url: str = "https://api.openai.com/v1",
        timeout_seconds: float = 30,
    ) -> None:
        if not api_key:
            raise ValueError("An OpenAI API key is required for the OpenAI embedding provider")
        self._model = model
        self._dimensions = dimensions
        self._version = version
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout_seconds,
        )

    @property
    def dimensions(self) -> int:
        return self._dimensions

    @property
    def version(self) -> str:
        return self._version

    async def embed(self, texts: list[str]) -> list[list[float]]:
        response = await self._client.post(
            "/embeddings",
            json={"model": self._model, "input": texts, "dimensions": self._dimensions},
        )
        response.raise_for_status()
        payload = response.json()
        ordered = sorted(payload["data"], key=lambda item: item["index"])
        return [[float(value) for value in item["embedding"]] for item in ordered]

    async def aclose(self) -> None:
        await self._client.aclose()


def create_embedding_provider(settings: Settings) -> EmbeddingProvider:
    if settings.embedding_provider == "openai":
        return OpenAIEmbeddingProvider(
            api_key=settings.embedding_openai_api_key or "",
            model=settings.embedding_openai_model,
            dimensions=settings.embedding_dimensions,
            version=settings.embedding_version,
            base_url=settings.embedding_openai_base_url,
        )
    return DeterministicEmbeddingProvider(settings.embedding_dimensions, settings.embedding_version)
