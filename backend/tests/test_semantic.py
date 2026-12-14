from __future__ import annotations

import json
import math
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from httpx import AsyncClient
from structlog.testing import capture_logs

from signalops.application.semantic import SemanticIndexingService
from signalops.domain.ai import AIBriefingContext, AICitationSourceType
from signalops.domain.search import SearchResultType
from signalops.domain.semantic import (
    EmbeddingProviderUnavailableError,
    EmbeddingQuotaExceededError,
    SemanticDocument,
    SemanticEntityType,
    SemanticIndexRecord,
    SemanticIndexStatus,
)
from signalops.infrastructure.ai_retrieval import SemanticAIRetriever
from signalops.infrastructure.embeddings import (
    DeterministicEmbeddingProvider,
    GeminiEmbeddingProvider,
    OpenAIEmbeddingProvider,
)
from signalops.infrastructure.qdrant import QdrantVectorStore


class InMemorySemanticRepository:
    def __init__(self, document: SemanticDocument) -> None:
        self.document = document
        self.record: SemanticIndexRecord | None = None

    async def load_document(
        self, organization_id: UUID, entity_type: SemanticEntityType, entity_id: UUID
    ) -> SemanticDocument | None:
        return (
            self.document
            if (organization_id, entity_type, entity_id)
            == (
                self.document.organization_id,
                self.document.entity_type,
                self.document.entity_id,
            )
            else None
        )

    async def get_record(
        self, organization_id: UUID, entity_type: SemanticEntityType, entity_id: UUID
    ) -> SemanticIndexRecord | None:
        return await self.load_document(organization_id, entity_type, entity_id) and self.record

    async def mark_indexing(
        self, document: SemanticDocument, content_hash: str, embedding_version: str
    ) -> SemanticIndexRecord:
        now = datetime.now(UTC)
        self.record = SemanticIndexRecord(
            self.record.id if self.record else uuid4(),
            document.organization_id,
            document.entity_type,
            document.entity_id,
            SemanticIndexStatus.INDEXING,
            content_hash,
            embedding_version,
            0,
            self.record.last_indexed_at if self.record else None,
            None,
            self.record.created_at if self.record else now,
            now,
        )
        return self.record

    async def mark_indexed(
        self,
        organization_id: UUID,
        entity_type: SemanticEntityType,
        entity_id: UUID,
        indexed_points: int,
    ) -> SemanticIndexRecord:
        assert self.record
        self.record = replace(
            self.record,
            status=SemanticIndexStatus.INDEXED,
            indexed_points=indexed_points,
            last_indexed_at=datetime.now(UTC),
        )
        return self.record

    async def mark_failed(
        self,
        organization_id: UUID,
        entity_type: SemanticEntityType,
        entity_id: UUID,
        error: str,
    ) -> SemanticIndexRecord:
        assert self.record
        self.record = replace(self.record, status=SemanticIndexStatus.FAILED, last_error=error)
        return self.record


class RecordingVectorStore:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[tuple[list[str], list[list[float]], str]] = []

    async def replace_entity(
        self,
        document: SemanticDocument,
        chunks: list[str],
        vectors: list[list[float]],
        embedding_version: str,
    ) -> None:
        if self.fail:
            raise httpx.ConnectError("Qdrant unavailable")
        self.calls.append((chunks, vectors, embedding_version))


def document() -> SemanticDocument:
    return SemanticDocument(
        uuid4(),
        SemanticEntityType.RUNBOOK,
        uuid4(),
        "Rollback the gateway.\n\n Validate latency before restoring traffic.",
        uuid4(),
        None,
        {"status": "published"},
    )


async def test_index_creation_hash_detection_duplicate_protection_and_versioning() -> None:
    source = document()
    repository = InMemorySemanticRepository(source)
    vectors = RecordingVectorStore()
    service = SemanticIndexingService(
        repository,
        DeterministicEmbeddingProvider(32, "local-v1"),
        vectors,
        chunk_characters=30,
    )
    assert await service.index(source.organization_id, source.entity_type, source.entity_id)
    original_hash = repository.record.content_hash if repository.record else None
    assert repository.record and repository.record.status == SemanticIndexStatus.INDEXED
    assert len(vectors.calls) == 1 and repository.record.indexed_points > 1
    assert not await service.index(source.organization_id, source.entity_type, source.entity_id)
    assert len(vectors.calls) == 1

    repository.document = replace(source, text=source.text + " Confirm authentication health.")
    assert await service.index(source.organization_id, source.entity_type, source.entity_id)
    assert repository.record and repository.record.content_hash != original_hash
    versioned = SemanticIndexingService(
        repository,
        DeterministicEmbeddingProvider(32, "local-v2"),
        vectors,
        chunk_characters=30,
    )
    assert await versioned.index(source.organization_id, source.entity_type, source.entity_id)
    assert repository.record and repository.record.embedding_version == "local-v2"


async def test_qdrant_outage_marks_failed_without_affecting_authoritative_data() -> None:
    source = document()
    repository = InMemorySemanticRepository(source)
    service = SemanticIndexingService(
        repository,
        DeterministicEmbeddingProvider(16, "local-v1"),
        RecordingVectorStore(fail=True),
        chunk_characters=100,
    )
    with pytest.raises(httpx.ConnectError):
        await service.index(source.organization_id, source.entity_type, source.entity_id)
    assert repository.document == source
    assert repository.record and repository.record.status == SemanticIndexStatus.FAILED
    assert "Qdrant unavailable" in (repository.record.last_error or "")


async def test_qdrant_creates_collection_and_uses_stable_point_ids() -> None:
    requests: list[tuple[str, str, dict[str, Any] | None]] = []
    collection_exists = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal collection_exists
        body = None
        if request.content:
            import json

            body = json.loads(request.content)
        requests.append((request.method, request.url.path, body))
        if request.method == "GET" and not collection_exists:
            return httpx.Response(404)
        if request.method == "PUT" and request.url.path == "/collections/runbooks":
            collection_exists = True
        return httpx.Response(200, json={"result": True})

    store = QdrantVectorStore("http://qdrant:6333", 2, transport=httpx.MockTransport(handler))
    source = document()
    try:
        await store.replace_entity(source, ["chunk"], [[0.1, 0.2]], "v1")
        await store.replace_entity(source, ["chunk"], [[0.1, 0.2]], "v1")
    finally:
        await store.aclose()
    upserts = [body for method, path, body in requests if path.endswith("/points")]
    deletes = [body for method, path, body in requests if path.endswith("/points/delete")]
    payload_indexes = [body for method, path, body in requests if path.endswith("/index")]
    assert len(upserts) == 2
    assert upserts[0]["points"][0]["id"] == upserts[1]["points"][0]["id"]
    assert payload_indexes == [
        {"field_name": "organization_id", "field_schema": "keyword"},
        {"field_name": "entity_id", "field_schema": "keyword"},
        {"field_name": "embedding_version", "field_schema": "keyword"},
    ]
    assert (
        deletes
        == [
            {
                "filter": {
                    "must": [
                        {
                            "key": "organization_id",
                            "match": {"value": str(source.organization_id)},
                        },
                        {"key": "entity_id", "match": {"value": str(source.entity_id)}},
                    ]
                }
            }
        ]
        * 2
    )
    assert any(path == "/collections/runbooks" for _, path, _ in requests)


async def test_qdrant_ensures_payload_indexes_for_existing_collection() -> None:
    requests: list[tuple[str, str, dict[str, Any] | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = None
        if request.content:
            import json

            body = json.loads(request.content)
        requests.append((request.method, request.url.path, body))
        return httpx.Response(200, json={"result": True})

    store = QdrantVectorStore("http://qdrant:6333", 2, transport=httpx.MockTransport(handler))
    try:
        await store.ensure_collection("runbooks")
        await store.ensure_collection("runbooks")
    finally:
        await store.aclose()

    assert requests == [
        ("GET", "/collections/runbooks", None),
        (
            "PUT",
            "/collections/runbooks/index",
            {"field_name": "organization_id", "field_schema": "keyword"},
        ),
        (
            "PUT",
            "/collections/runbooks/index",
            {"field_name": "entity_id", "field_schema": "keyword"},
        ),
        (
            "PUT",
            "/collections/runbooks/index",
            {"field_name": "embedding_version", "field_schema": "keyword"},
        ),
    ]


async def test_qdrant_delete_organization_ensures_payload_indexes() -> None:
    requests: list[tuple[str, str, dict[str, Any] | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = None
        if request.content:
            import json

            body = json.loads(request.content)
        requests.append((request.method, request.url.path, body))
        return httpx.Response(200, json={"result": True})

    store = QdrantVectorStore("http://qdrant:6333", 2, transport=httpx.MockTransport(handler))
    organization_id = uuid4()
    try:
        await store.delete_organization(organization_id)
    finally:
        await store.aclose()

    delete_paths = [path for method, path, _ in requests if path.endswith("/points/delete")]
    assert len(delete_paths) == len(SemanticEntityType)
    for delete_path in delete_paths:
        collection_path = delete_path.removesuffix("/points/delete")
        collection_requests = [
            (method, path, body)
            for method, path, body in requests
            if path.startswith(f"{collection_path}/")
        ]
        assert collection_requests == [
            (
                "PUT",
                f"{collection_path}/index",
                {"field_name": "organization_id", "field_schema": "keyword"},
            ),
            (
                "PUT",
                f"{collection_path}/index",
                {"field_name": "entity_id", "field_schema": "keyword"},
            ),
            (
                "PUT",
                f"{collection_path}/index",
                {"field_name": "embedding_version", "field_schema": "keyword"},
            ),
            (
                "POST",
                delete_path,
                {
                    "filter": {
                        "must": [
                            {
                                "key": "organization_id",
                                "match": {"value": str(organization_id)},
                            }
                        ]
                    }
                },
            ),
        ]


async def test_qdrant_delete_logs_full_error_response_before_raising() -> None:
    error_body = '{"status":{"error":"invalid points selector"},"time":0.0}'

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path.endswith("/points/delete"):
            return httpx.Response(400, text=error_body)
        return httpx.Response(200, json={"result": True})

    store = QdrantVectorStore("http://qdrant:6333", 2, transport=httpx.MockTransport(handler))
    try:
        with capture_logs() as logs, pytest.raises(httpx.HTTPStatusError):
            await store.replace_entity(document(), ["chunk"], [[0.1, 0.2]], "v1")
    finally:
        await store.aclose()

    assert logs == [
        {
            "event": "qdrant_request_failed",
            "log_level": "error",
            "method": "POST",
            "url": "http://qdrant:6333/collections/runbooks/points/delete?wait=true",
            "status_code": 400,
            "response_body": error_body,
        }
    ]


async def test_semantic_operations_reject_unauthenticated(client: AsyncClient) -> None:
    assert (await client.get("/api/v1/operations/semantic-index")).status_code == 401
    assert (
        await client.post(f"/api/v1/operations/semantic-index/runbook/{uuid4()}/retry")
    ).status_code == 401


def _unit_vec(dims: int, active: int = 0) -> list[float]:
    vec = [0.0] * dims
    vec[active % dims] = 1.0
    return vec


async def test_gemini_embedding_v2_native_requests_task_formatting_and_batching() -> None:
    captured: list[tuple[str, str, httpx.Headers, dict[str, Any]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        captured.append((request.method, str(request.url), request.headers, body))
        if request.url.path.endswith(":batchEmbedContents"):
            count = len(body["requests"])
            return httpx.Response(
                200,
                json={"embeddings": [{"values": _unit_vec(128, i)} for i in range(count)]},
            )
        return httpx.Response(200, json={"embedding": {"values": _unit_vec(128, 7)}})

    secret = "AIzaTestSecretKey123456"
    provider = GeminiEmbeddingProvider(
        api_key=secret,
        model="gemini-embedding-2",
        dimensions=128,
        version="gemini-embedding-2-v1-128",
        max_batch_size=2,
        transport=httpx.MockTransport(handler),
    )
    try:
        docs = await provider.embed_documents(["doc one", "doc two", "doc three"])
        qry = await provider.embed_query("gateway timeout")
    finally:
        await provider.aclose()

    assert len(docs) == 3
    assert docs[0] == _unit_vec(128, 0)
    assert docs[1] == _unit_vec(128, 1)
    assert docs[2] == _unit_vec(128, 7)
    assert qry == _unit_vec(128, 7)

    # First call: batch of 2 -> :batchEmbedContents; second: 1 -> :embedContent; third: query
    assert captured[0][1].endswith("/models/gemini-embedding-2:batchEmbedContents")
    assert captured[1][1].endswith("/models/gemini-embedding-2:embedContent")
    assert captured[2][1].endswith("/models/gemini-embedding-2:embedContent")
    for _, url, headers, _ in captured:
        assert secret not in url
        assert headers.get("x-goog-api-key") == secret

    batch_reqs = captured[0][3]["requests"]
    assert batch_reqs[0]["content"]["parts"][0]["text"] == "title: none | text: doc one"
    assert batch_reqs[1]["content"]["parts"][0]["text"] == "title: none | text: doc two"
    assert "taskType" not in batch_reqs[0]
    assert batch_reqs[0]["outputDimensionality"] == 128

    qry_body = captured[2][3]
    assert qry_body["content"]["parts"][0]["text"] == "task: search result | query: gateway timeout"
    assert "taskType" not in qry_body


async def test_gemini_embedding_v1_uses_task_type_and_normalizes_vectors() -> None:
    captured: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        captured.append(body)
        if request.url.path.endswith(":batchEmbedContents"):
            return httpx.Response(
                200,
                json={"embeddings": [{"values": [3.0, 4.0] + [0.0] * 126} for _ in range(2)]},
            )
        return httpx.Response(200, json={"embedding": {"values": [0.0, 5.0] + [0.0] * 126}})

    provider = GeminiEmbeddingProvider(
        api_key="AIzaTestKeyV1",
        model="gemini-embedding-001",
        dimensions=128,
        version="gemini-embedding-001-v1-128",
        transport=httpx.MockTransport(handler),
    )
    try:
        docs = await provider.embed_documents(["alpha", "beta"], title="Runbook")
        qry = await provider.embed_query("find runbook")
    finally:
        await provider.aclose()

    assert captured[0]["requests"][0]["taskType"] == "RETRIEVAL_DOCUMENT"
    assert captured[0]["requests"][0]["title"] == "Runbook"
    assert captured[1]["taskType"] == "RETRIEVAL_QUERY"
    assert math.isclose(math.sqrt(sum(x * x for x in docs[0])), 1.0, rel_tol=1e-5)
    assert math.isclose(qry[1], 1.0, rel_tol=1e-5)


@pytest.mark.parametrize(
    "response_factory",
    [
        lambda: httpx.Response(200, json={"embeddings": [{"values": _unit_vec(128)}]}),
        lambda: httpx.Response(200, json={"embedding": {"values": [0.1, 0.2]}}),
        lambda: httpx.Response(
            200,
            text=json.dumps({"embedding": {"values": [float("nan")] + [0.0] * 127}}),
            headers={"content-type": "application/json"},
        ),
        lambda: httpx.Response(
            200,
            text=json.dumps({"embedding": {"values": [float("inf")] + [0.0] * 127}}),
            headers={"content-type": "application/json"},
        ),
        lambda: httpx.Response(200, json={"embedding": {"values": [0.0] * 128}}),
        lambda: httpx.Response(200, json={"embedding": {"values": ["bad"] * 128}}),
        lambda: httpx.Response(200, text="not-json"),
    ],
)
async def test_gemini_embedding_rejects_malformed_or_invalid_vectors(
    response_factory: Any,
) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return response_factory()

    provider = GeminiEmbeddingProvider(
        api_key="AIzaTestMalformed",
        model="gemini-embedding-2",
        dimensions=128,
        transport=httpx.MockTransport(handler),
    )
    try:
        with pytest.raises(EmbeddingProviderUnavailableError):
            if response_factory().text.startswith('{"embeddings"'):
                await provider.embed_documents(["one", "two"])
            else:
                await provider.embed_query("one")
    finally:
        await provider.aclose()


async def test_gemini_embedding_auth_failure_and_429_retry_behavior() -> None:
    secret = "AIzaSecretAuthFailureKey999"
    attempts = 0
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    def auth_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"error": {"message": f"invalid key {secret}"}})

    auth_provider = GeminiEmbeddingProvider(
        api_key=secret,
        dimensions=128,
        max_retries=2,
        transport=httpx.MockTransport(auth_handler),
        sleep_fn=fake_sleep,
    )
    try:
        with pytest.raises(EmbeddingProviderUnavailableError) as exc_info:
            await auth_provider.embed_query("test")
        assert secret not in str(exc_info.value)
        assert sleeps == []
    finally:
        await auth_provider.aclose()

    def retry_handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, headers={"Retry-After": "1"})
        return httpx.Response(200, json={"embedding": {"values": _unit_vec(128)}})

    retry_provider = GeminiEmbeddingProvider(
        api_key=secret,
        dimensions=128,
        max_retries=1,
        max_retry_after_seconds=2.0,
        transport=httpx.MockTransport(retry_handler),
        sleep_fn=fake_sleep,
    )
    try:
        vec = await retry_provider.embed_query("retry query")
        assert len(vec) == 128
        assert attempts == 2
        assert sleeps == [1.0]
    finally:
        await retry_provider.aclose()

    def high_retry_after_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"Retry-After": "30"})

    capped_provider = GeminiEmbeddingProvider(
        api_key=secret,
        dimensions=128,
        max_retries=1,
        max_retry_after_seconds=5.0,
        transport=httpx.MockTransport(high_retry_after_handler),
        sleep_fn=fake_sleep,
    )
    try:
        with pytest.raises(EmbeddingQuotaExceededError) as quota_exc:
            await capped_provider.embed_query("capped")
        assert quota_exc.value.retry_after_seconds == 30.0
        assert sleeps == [1.0]  # did not sleep 30s
    finally:
        await capped_provider.aclose()


async def test_openai_embedding_provider_preserves_strict_index_parsing() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [{"embedding": [0.1, 0.2]}]})

    provider = OpenAIEmbeddingProvider(
        api_key="sk-test",
        model="text-embedding-3-small",
        dimensions=2,
        version="openai-v1",
    )
    await provider.aclose()
    provider._client = httpx.AsyncClient(
        base_url="https://api.openai.com/v1",
        transport=httpx.MockTransport(handler),
    )
    try:
        with pytest.raises(KeyError):
            await provider.embed(["hello"])
    finally:
        await provider.aclose()


async def test_qdrant_validates_collection_dimensions_and_retrieval_uses_query_method() -> None:
    def mismatch_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "result": {"config": {"params": {"vectors": {"size": 256, "distance": "Cosine"}}}}
            },
        )

    store = QdrantVectorStore(
        "http://qdrant:6333", 768, transport=httpx.MockTransport(mismatch_handler)
    )
    try:
        with pytest.raises(ValueError, match="256.*768"):
            await store.ensure_collection("incidents")
    finally:
        await store.aclose()

    class SpyEmbeddings(DeterministicEmbeddingProvider):
        def __init__(self) -> None:
            super().__init__(8, "spy-v1")
            self.doc_calls = 0
            self.query_calls = 0

        async def embed_documents(
            self, texts: list[str], *, title: str | None = None
        ) -> list[list[float]]:
            self.doc_calls += 1
            return await super().embed_documents(texts, title=title)

        async def embed_query(self, text: str) -> list[float]:
            self.query_calls += 1
            return await super().embed_query(text)

    spy = SpyEmbeddings()
    source = document()
    repo = InMemorySemanticRepository(source)
    indexing = SemanticIndexingService(repo, spy, RecordingVectorStore(), chunk_characters=100)
    await indexing.index(source.organization_id, source.entity_type, source.entity_id)
    assert spy.doc_calls == 1 and spy.query_calls == 0

    class DummyStore:
        async def search(self, *_args: Any, **_kwargs: Any) -> list[Any]:
            return []

    class DummyRepo:
        async def hydrate_semantic(self, *_args: Any, **_kwargs: Any) -> tuple[list[Any], int]:
            return [], 0

    retriever = SemanticAIRetriever(spy, DummyStore(), DummyRepo())  # type: ignore[arg-type]
    ctx = AIBriefingContext(uuid4(), {"title": "Checkout 502", "description": "Timeout"}, [], {})
    await retriever.retrieve(source.organization_id, ctx)
    assert spy.query_calls == 1
    assert AICitationSourceType.INCIDENT.value == "incident"


async def test_qdrant_search_excludes_mismatched_embedding_versions() -> None:
    matching_id, stale_id, org = uuid4(), uuid4(), uuid4()
    captured_payloads: list[dict[str, Any]] = []

    def search_handler(request: httpx.Request) -> httpx.Response:
        captured_payloads.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "result": [
                    {
                        "score": 0.95,
                        "payload": {
                            "entity_id": str(stale_id),
                            "embedding_version": "gemini-embedding-001-v1-768",
                        },
                    },
                    {
                        "score": 0.88,
                        "payload": {
                            "entity_id": str(matching_id),
                            "embedding_version": "gemini-embedding-2-v1-768",
                        },
                    },
                ]
            },
        )

    store = QdrantVectorStore(
        "http://qdrant:6333",
        4,
        transport=httpx.MockTransport(search_handler),
        embedding_version="gemini-embedding-2-v1-768",
    )
    try:
        candidates = await store.search(
            org, [0.5, 0.5, 0.5, 0.5], result_type=SearchResultType.INCIDENT, limit=10
        )
    finally:
        await store.aclose()

    assert captured_payloads[0]["filter"]["must"] == [
        {"key": "organization_id", "match": {"value": str(org)}},
        {"key": "embedding_version", "match": {"value": "gemini-embedding-2-v1-768"}},
    ]
    assert [c.entity_id for c in candidates] == [matching_id]
