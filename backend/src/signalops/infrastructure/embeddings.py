from __future__ import annotations

import asyncio
import hashlib
import math
import re
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
from redis.asyncio import Redis

from signalops.application.semantic_ports import EmbeddingBudgetGuard, EmbeddingProvider
from signalops.domain.semantic import EmbeddingProviderUnavailableError, EmbeddingQuotaExceededError
from signalops.infrastructure.rate_limits import RedisEmbeddingBudgetGuard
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

    async def embed_documents(
        self, texts: list[str], *, title: str | None = None
    ) -> list[list[float]]:
        del title
        return await self.embed(texts)

    async def embed_query(self, text: str) -> list[float]:
        return (await self.embed([text]))[0]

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

    async def embed_documents(
        self, texts: list[str], *, title: str | None = None
    ) -> list[list[float]]:
        del title
        return await self.embed(texts)

    async def embed_query(self, text: str) -> list[float]:
        return (await self.embed([text]))[0]

    async def aclose(self) -> None:
        await self._client.aclose()


class GeminiEmbeddingProvider:
    """Native Google Gemini REST embedding adapter (:embedContent / :batchEmbedContents)."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "gemini-embedding-2",
        dimensions: int = 768,
        version: str = "gemini-embedding-2-v1-768",
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        timeout_seconds: float = 15.0,
        max_batch_size: int = 25,
        max_input_chars: int = 16_000,
        max_concurrency: int = 4,
        max_retries: int = 1,
        max_retry_after_seconds: float = 5.0,
        transport: httpx.AsyncBaseTransport | None = None,
        budget_guard: EmbeddingBudgetGuard | None = None,
        sleep_fn: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        cleaned_key = api_key.strip()
        if not cleaned_key:
            raise ValueError("A Gemini API key is required for the Gemini embedding provider")
        cleaned_model = model.strip().removeprefix("models/")
        if not cleaned_model:
            raise ValueError("A Gemini embedding model is required")
        if not (128 <= dimensions <= 3072):
            raise ValueError("Gemini embedding dimensions must be between 128 and 3072")
        if not (1 <= max_batch_size <= 100):
            raise ValueError("Gemini embedding batch size must be between 1 and 100")
        if max_input_chars < 1:
            raise ValueError("Gemini max_input_chars must be positive")
        self._api_key = cleaned_key
        self._model = cleaned_model
        self._dimensions = dimensions
        self._version = version
        self._max_batch_size = max_batch_size
        self._max_input_chars = max_input_chars
        self._max_retries = max(0, max_retries)
        self._max_retry_after_seconds = max(0.0, max_retry_after_seconds)
        self._semaphore = asyncio.Semaphore(max(1, max_concurrency))
        self._budget_guard = budget_guard
        self._sleep = sleep_fn
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"x-goog-api-key": self._api_key},
            timeout=timeout_seconds,
            transport=transport,
        )

    @property
    def dimensions(self) -> int:
        return self._dimensions

    @property
    def version(self) -> str:
        return self._version

    @property
    def model(self) -> str:
        return self._model

    @property
    def _uses_prompt_task_instructions(self) -> bool:
        return "embedding-2" in self._model.lower()

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return await self.embed_documents(texts)

    async def embed_documents(
        self, texts: list[str], *, title: str | None = None
    ) -> list[list[float]]:
        if not texts:
            return []
        validated = [self._validate_text(text) for text in texts]
        results: list[list[float]] = []
        for start in range(0, len(validated), self._max_batch_size):
            batch = validated[start : start + self._max_batch_size]
            results.extend(await self._embed_document_batch(batch, title=title))
        return results

    async def embed_query(self, text: str) -> list[float]:
        cleaned = self._validate_text(text)
        request_body = self._build_query_request(cleaned)
        formatted_text = str(request_body["content"]["parts"][0]["text"])
        payload = await self._post_with_retry(
            f"/models/{self._model}:embedContent",
            request_body,
            estimated_tokens=self._estimate_tokens([formatted_text]),
        )
        raw_embedding = payload.get("embedding") if isinstance(payload, dict) else None
        if not isinstance(raw_embedding, dict):
            raise EmbeddingProviderUnavailableError(
                "Gemini embedContent response is missing 'embedding'"
            )
        return self._validate_vector(raw_embedding.get("values"))

    async def _embed_document_batch(
        self, texts: list[str], *, title: str | None
    ) -> list[list[float]]:
        requests = [self._build_document_request(item, title=title) for item in texts]
        formatted_texts = [str(req["content"]["parts"][0]["text"]) for req in requests]
        estimated_tokens = self._estimate_tokens(formatted_texts)
        if len(requests) == 1:
            payload = await self._post_with_retry(
                f"/models/{self._model}:embedContent",
                requests[0],
                estimated_tokens=estimated_tokens,
            )
            raw_embedding = payload.get("embedding") if isinstance(payload, dict) else None
            if not isinstance(raw_embedding, dict):
                raise EmbeddingProviderUnavailableError(
                    "Gemini embedContent response is missing 'embedding'"
                )
            return [self._validate_vector(raw_embedding.get("values"))]

        payload = await self._post_with_retry(
            f"/models/{self._model}:batchEmbedContents",
            {"requests": requests},
            estimated_tokens=estimated_tokens,
        )
        raw_embeddings = payload.get("embeddings") if isinstance(payload, dict) else None
        if not isinstance(raw_embeddings, list) or len(raw_embeddings) != len(texts):
            got = len(raw_embeddings) if isinstance(raw_embeddings, list) else "invalid"
            raise EmbeddingProviderUnavailableError(
                f"Gemini batchEmbedContents returned {got} vectors for {len(texts)} inputs"
            )
        vectors: list[list[float]] = []
        for item in raw_embeddings:
            if not isinstance(item, dict):
                raise EmbeddingProviderUnavailableError(
                    "Gemini batchEmbedContents returned malformed embedding item"
                )
            vectors.append(self._validate_vector(item.get("values")))
        return vectors

    def _build_document_request(self, text: str, *, title: str | None) -> dict[str, Any]:
        if self._uses_prompt_task_instructions:
            safe_title = title.strip() if title and title.strip() else "none"
            formatted = f"title: {safe_title} | text: {text}"
            return {
                "model": f"models/{self._model}",
                "content": {"parts": [{"text": formatted}]},
                "outputDimensionality": self._dimensions,
            }
        body: dict[str, Any] = {
            "model": f"models/{self._model}",
            "content": {"parts": [{"text": text}]},
            "taskType": "RETRIEVAL_DOCUMENT",
            "outputDimensionality": self._dimensions,
        }
        if title and title.strip():
            body["title"] = title.strip()
        return body

    def _build_query_request(self, text: str) -> dict[str, Any]:
        if self._uses_prompt_task_instructions:
            return {
                "model": f"models/{self._model}",
                "content": {"parts": [{"text": f"task: search result | query: {text}"}]},
                "outputDimensionality": self._dimensions,
            }
        return {
            "model": f"models/{self._model}",
            "content": {"parts": [{"text": text}]},
            "taskType": "RETRIEVAL_QUERY",
            "outputDimensionality": self._dimensions,
        }

    async def _post_with_retry(
        self, path: str, json_payload: dict[str, Any], *, estimated_tokens: int
    ) -> dict[str, Any]:
        for attempt in range(self._max_retries + 1):
            if self._budget_guard is not None:
                await self._budget_guard.authorize(
                    estimated_tokens=estimated_tokens, request_count=1
                )
            try:
                async with self._semaphore:
                    response = await self._client.post(path, json=json_payload)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if attempt < self._max_retries:
                    await self._sleep(0.5 * (2**attempt))
                    continue
                raise EmbeddingProviderUnavailableError(
                    self._sanitize_error(f"Gemini embedding request failed ({type(exc).__name__})")
                ) from exc

            if response.status_code in {401, 403}:
                raise EmbeddingProviderUnavailableError(
                    "Gemini embedding provider authentication failed"
                )
            if response.status_code == 429:
                retry_after = self._parse_retry_after(response.headers.get("Retry-After"))
                if attempt < self._max_retries and (
                    retry_after is None or retry_after <= self._max_retry_after_seconds
                ):
                    delay = retry_after if retry_after is not None else 0.5 * (2**attempt)
                    await self._sleep(max(0.0, delay))
                    continue
                raise EmbeddingQuotaExceededError(
                    "Gemini embedding provider rate limit exceeded",
                    retry_after_seconds=retry_after,
                )
            if response.status_code in {500, 502, 503, 504}:
                if attempt < self._max_retries:
                    await self._sleep(0.5 * (2**attempt))
                    continue
                raise EmbeddingProviderUnavailableError(
                    f"Gemini embedding provider returned HTTP {response.status_code}"
                )
            if response.is_error:
                raise EmbeddingProviderUnavailableError(
                    f"Gemini embedding provider rejected request with HTTP {response.status_code}"
                )
            try:
                parsed = response.json()
            except ValueError as exc:
                raise EmbeddingProviderUnavailableError(
                    "Gemini embedding provider returned invalid JSON"
                ) from exc
            if not isinstance(parsed, dict):
                raise EmbeddingProviderUnavailableError(
                    "Gemini embedding provider returned unexpected response payload"
                )
            return parsed

        raise EmbeddingProviderUnavailableError("Gemini embedding request failed")

    def _validate_text(self, text: str) -> str:
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("Embedding input text cannot be empty")
        if len(cleaned) > self._max_input_chars:
            raise ValueError(
                f"Embedding input text exceeds maximum length of {self._max_input_chars} characters"
            )
        return cleaned

    def _validate_vector(self, raw_values: object) -> list[float]:
        if not isinstance(raw_values, list) or len(raw_values) != self._dimensions:
            got = len(raw_values) if isinstance(raw_values, list) else type(raw_values).__name__
            raise EmbeddingProviderUnavailableError(
                f"Gemini embedding dimension mismatch (got {got}, expected {self._dimensions})"
            )
        vector: list[float] = []
        for value in raw_values:
            if isinstance(value, bool) or not isinstance(value, int | float):
                raise EmbeddingProviderUnavailableError(
                    "Gemini embedding contains non-numeric coordinate"
                )
            numeric = float(value)
            if not math.isfinite(numeric):
                raise EmbeddingProviderUnavailableError(
                    "Gemini embedding contains non-finite coordinate"
                )
            vector.append(numeric)
        norm = math.sqrt(sum(item * item for item in vector))
        if norm <= 0.0:
            raise EmbeddingProviderUnavailableError("Gemini embedding vector has zero norm")
        if abs(norm - 1.0) > 1e-4:
            return [item / norm for item in vector]
        return vector

    @staticmethod
    def _estimate_tokens(texts: list[str]) -> int:
        return max(
            1,
            sum(max(1, (max(len(text), len(text.encode("utf-8"))) + 2) // 3) for text in texts),
        )

    @staticmethod
    def _parse_retry_after(raw: str | None) -> float | None:
        if not raw:
            return None
        try:
            value = float(raw.strip())
        except ValueError:
            return None
        return max(0.0, value) if math.isfinite(value) else None

    def _sanitize_error(self, message: str) -> str:
        cleaned = message.replace(self._api_key, "[REDACTED]")
        cleaned = re.sub(r"\bAIza[0-9A-Za-z\-_]{10,}\b", "[REDACTED]", cleaned)
        return re.sub(r"Bearer\s+[A-Za-z0-9._\-]+", "Bearer [REDACTED]", cleaned, flags=re.I)

    async def aclose(self) -> None:
        await self._client.aclose()


def create_embedding_provider(
    settings: Settings,
    *,
    redis: Redis | None = None,
    budget_guard: EmbeddingBudgetGuard | None = None,
    max_retries: int = 1,
) -> EmbeddingProvider:
    if settings.embedding_provider == "openai":
        return OpenAIEmbeddingProvider(
            api_key=(
                settings.embedding_openai_api_key.get_secret_value()
                if settings.embedding_openai_api_key
                else ""
            ),
            model=settings.embedding_openai_model,
            dimensions=settings.embedding_dimensions,
            version=settings.embedding_version,
            base_url=settings.embedding_openai_base_url,
            timeout_seconds=settings.embedding_timeout_seconds,
        )
    if settings.embedding_provider == "gemini":
        guard = budget_guard
        if guard is None and redis is not None:
            guard = RedisEmbeddingBudgetGuard(
                redis,
                provider="gemini",
                rpm_limit=settings.embedding_gemini_rpm_limit,
                tpm_limit=settings.embedding_gemini_tpm_limit,
                rpd_limit=settings.embedding_gemini_rpd_limit,
            )
        return GeminiEmbeddingProvider(
            api_key=(
                settings.embedding_gemini_api_key.get_secret_value()
                if settings.embedding_gemini_api_key
                else ""
            ),
            model=settings.embedding_gemini_model,
            dimensions=settings.embedding_dimensions,
            version=settings.embedding_version,
            base_url=settings.embedding_gemini_base_url,
            timeout_seconds=settings.embedding_timeout_seconds,
            max_batch_size=settings.embedding_gemini_max_batch_size,
            max_input_chars=settings.embedding_gemini_max_input_chars,
            max_concurrency=settings.embedding_gemini_max_concurrency,
            max_retries=max_retries,
            budget_guard=guard,
        )
    return DeterministicEmbeddingProvider(settings.embedding_dimensions, settings.embedding_version)
