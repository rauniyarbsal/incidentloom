from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from httpx import AsyncClient
from structlog.testing import capture_logs

from signalops.application.semantic import SemanticIndexingService
from signalops.domain.semantic import (
    SemanticDocument,
    SemanticEntityType,
    SemanticIndexRecord,
    SemanticIndexStatus,
)
from signalops.infrastructure.embeddings import DeterministicEmbeddingProvider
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
