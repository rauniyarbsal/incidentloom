from __future__ import annotations

import json
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

import httpx
import pytest
from httpx import AsyncClient

from signalops.application.search import SearchService
from signalops.domain.identity import Principal, Role
from signalops.domain.search import (
    InvalidSearchError,
    RetrievalMode,
    SearchMode,
    SearchResult,
    SearchResultType,
    SemanticRetrievalUnavailableError,
    SemanticSearchCandidate,
    SemanticSearchQuotaExceededError,
)
from signalops.domain.semantic import EmbeddingProviderUnavailableError, EmbeddingQuotaExceededError
from signalops.infrastructure.qdrant import QdrantVectorStore
from signalops.interfaces.api.dependencies import get_current_principal, get_search_service
from signalops.interfaces.api.main import app


def principal(organization_id: UUID, role: Role = Role.ADMIN) -> Principal:
    return Principal(
        uuid4(),
        organization_id,
        uuid4(),
        "search@example.com",
        "Searcher",
        "Search Org",
        "search-org",
        role,
    )


@dataclass
class Record:
    organization_id: UUID
    result: SearchResult
    text: str
    service_id: UUID | None = None
    incident_id: UUID | None = None
    status: str | None = None


class InMemorySearchRepository:
    def __init__(self, records: list[Record]) -> None:
        self.records = records
        self.last_published_only = False

    async def search(
        self, organization_id: UUID, **filters: object
    ) -> tuple[list[SearchResult], int]:
        self.last_published_only = bool(filters["published_runbooks_only"])
        items = [record for record in self.records if record.organization_id == organization_id]
        query = filters.get("query")
        if query:
            items = [record for record in items if str(query).lower() in record.text.lower()]
        result_type = filters.get("result_type")
        if result_type:
            items = [record for record in items if record.result.type == result_type]
        service_id = filters.get("service_id")
        if service_id:
            items = [record for record in items if record.service_id == service_id]
        incident_id = filters.get("incident_id")
        if incident_id:
            items = [record for record in items if record.incident_id == incident_id]
        status = filters.get("status")
        if status:
            items = [record for record in items if record.status == status]
        if self.last_published_only:
            items = [
                record
                for record in items
                if not (
                    record.result.type == SearchResultType.RUNBOOK and record.status != "published"
                )
            ]
        offset, limit = int(filters["offset"]), int(filters["limit"])
        return [record.result for record in items[offset : offset + limit]], len(items)

    async def hydrate_semantic(
        self,
        organization_id: UUID,
        candidates: list[SemanticSearchCandidate],
        **filters: object,
    ) -> tuple[list[SearchResult], int]:
        self.last_published_only = bool(filters["published_runbooks_only"])
        by_id = {
            record.result.id: record
            for record in self.records
            if record.organization_id == organization_id
        }
        records = [by_id[item.entity_id] for item in candidates if item.entity_id in by_id]
        if self.last_published_only:
            records = [
                record
                for record in records
                if record.result.type != SearchResultType.RUNBOOK or record.status == "published"
            ]
        service_id = filters.get("service_id")
        incident_id = filters.get("incident_id")
        status = filters.get("status")
        if service_id:
            records = [record for record in records if record.service_id == service_id]
        if incident_id:
            records = [record for record in records if record.incident_id == incident_id]
        if status:
            records = [record for record in records if record.status == status]
        score_by_id = {item.entity_id: item.score for item in candidates}
        results = [
            replace(
                record.result,
                score=score_by_id[record.result.id],
                retrieval_mode=RetrievalMode.SEMANTIC,
                source_entity_id=record.result.id,
            )
            for record in records
        ]
        offset, limit = int(filters["offset"]), int(filters["limit"])
        return results[offset : offset + limit], len(results)


class FakeEmbeddings:
    dimensions = 2
    version = "test-v1"

    def __init__(self) -> None:
        self.query_calls: list[str] = []
        self.document_calls: list[list[str]] = []

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [[0.4, 0.6] for _ in texts]

    async def embed_documents(
        self, texts: list[str], *, title: str | None = None
    ) -> list[list[float]]:
        del title
        self.document_calls.append(texts)
        return [[0.4, 0.6] for _ in texts]

    async def embed_query(self, text: str) -> list[float]:
        self.query_calls.append(text)
        return [0.4, 0.6]


class FakeSemanticStore:
    def __init__(
        self, candidates: list[SemanticSearchCandidate], *, unavailable: bool = False
    ) -> None:
        self.candidates = candidates
        self.unavailable = unavailable
        self.organization_id: UUID | None = None

    async def search(
        self,
        organization_id: UUID,
        vector: list[float],
        *,
        result_type: SearchResultType | None,
        limit: int,
    ) -> list[SemanticSearchCandidate]:
        self.organization_id = organization_id
        if self.unavailable:
            raise SemanticRetrievalUnavailableError("The semantic index is unavailable")
        items = [
            item for item in self.candidates if result_type is None or item.type == result_type
        ]
        return items[:limit]


def result(
    result_type: SearchResultType,
    title: str,
    *,
    incident_id: UUID | None = None,
    service_id: UUID | None = None,
) -> SearchResult:
    item_id = uuid4()
    return SearchResult(
        item_id,
        result_type,
        title,
        "rollback timeout latency",
        "content",
        f"/{result_type.value}/{item_id}",
        incident_id,
        service_id,
        datetime.now(UTC),
        datetime.now(UTC),
        0.5,
    )


def fixtures(organization_id: UUID) -> tuple[list[Record], UUID, UUID]:
    incident_id, service_id = uuid4(), uuid4()
    return (
        [
            Record(
                organization_id,
                result(SearchResultType.INCIDENT, "Gateway latency", incident_id=incident_id),
                "gateway rollback latency",
                service_id,
                incident_id,
                "resolved",
            ),
            Record(
                organization_id,
                result(SearchResultType.SERVICE, "API Gateway", service_id=service_id),
                "gateway timeout service",
                service_id,
                incident_id,
                "production",
            ),
            Record(
                organization_id,
                result(SearchResultType.RUNBOOK, "Gateway rollback", service_id=service_id),
                "controlled rollback remediation",
                service_id,
                incident_id,
                "published",
            ),
            Record(
                organization_id,
                result(SearchResultType.RUNBOOK, "Draft rollback", service_id=service_id),
                "draft rollback",
                service_id,
                incident_id,
                "draft",
            ),
            Record(
                organization_id,
                result(
                    SearchResultType.EVIDENCE,
                    "Timeout sample",
                    incident_id=incident_id,
                    service_id=service_id,
                ),
                "timeout latency evidence",
                service_id,
                incident_id,
                "resolved",
            ),
            Record(
                organization_id,
                result(
                    SearchResultType.TIMELINE_EVENT, "Rollback decision", incident_id=incident_id
                ),
                "rollback completed",
                service_id,
                incident_id,
                "resolved",
            ),
        ],
        incident_id,
        service_id,
    )


@pytest.mark.parametrize("result_type", list(SearchResultType))
async def test_searches_each_supported_result_type(result_type: SearchResultType) -> None:
    org = uuid4()
    records, _incident, _service = fixtures(org)
    search = SearchService(InMemorySearchRepository(records))
    query = (
        "timeout"
        if result_type in {SearchResultType.SERVICE, SearchResultType.EVIDENCE}
        else "rollback"
    )
    items, _total, _mode = await search.search(
        principal(org),
        query=query,
        result_type=result_type,
        service_id=None,
        incident_id=None,
        status=None,
        offset=0,
        limit=25,
    )
    assert items and all(item.type == result_type for item in items)


async def test_filters_service_incident_status_and_organization() -> None:
    org = uuid4()
    records, incident_id, service_id = fixtures(org)
    other = result(SearchResultType.INCIDENT, "Other tenant", incident_id=uuid4())
    records.append(Record(uuid4(), other, "rollback", None, other.related_incident_id, "resolved"))
    search = SearchService(InMemorySearchRepository(records))
    items, total, _mode = await search.search(
        principal(org),
        query=None,
        result_type=None,
        service_id=service_id,
        incident_id=incident_id,
        status="resolved",
        offset=0,
        limit=25,
    )
    assert total == 3
    assert all(item.title != "Other tenant" for item in items)


async def test_runbook_visibility_by_role() -> None:
    org = uuid4()
    records, _incident, _service = fixtures(org)
    repository = InMemorySearchRepository(records)
    search = SearchService(repository)
    viewer_items, _, _mode = await search.search(
        principal(org, Role.VIEWER),
        query="rollback",
        result_type=SearchResultType.RUNBOOK,
        service_id=None,
        incident_id=None,
        status=None,
        offset=0,
        limit=25,
    )
    assert repository.last_published_only is True
    assert [item.title for item in viewer_items] == ["Gateway rollback"]
    admin_items, _, _mode = await search.search(
        principal(org),
        query="rollback",
        result_type=SearchResultType.RUNBOOK,
        service_id=None,
        incident_id=None,
        status=None,
        offset=0,
        limit=25,
    )
    assert len(admin_items) == 2


async def test_semantic_search_hydrates_results_and_applies_org_type_and_visibility() -> None:
    org = uuid4()
    records, _incident_id, _service_id = fixtures(org)
    candidates = [
        SemanticSearchCandidate(record.result.id, record.result.type, 0.9 - index * 0.05)
        for index, record in enumerate(records)
    ]
    stale = SemanticSearchCandidate(uuid4(), SearchResultType.RUNBOOK, 0.99)
    store = FakeSemanticStore([stale, *candidates])
    repository = InMemorySearchRepository(records)
    embeddings = FakeEmbeddings()
    search = SearchService(repository, embeddings, store)

    items, total, mode = await search.search(
        principal(org, Role.VIEWER),
        query="authentication timeout",
        mode=SearchMode.SEMANTIC,
        result_type=None,
        service_id=None,
        incident_id=None,
        status=None,
        offset=0,
        limit=25,
    )

    assert mode == RetrievalMode.SEMANTIC
    assert embeddings.query_calls == ["authentication timeout"]
    assert embeddings.document_calls == []
    assert store.organization_id == org
    assert total == len(records) - 1  # draft runbook is hidden; stale point is discarded
    assert {item.type for item in items} >= {
        SearchResultType.INCIDENT,
        SearchResultType.RUNBOOK,
        SearchResultType.EVIDENCE,
    }
    assert all(item.retrieval_mode == RetrievalMode.SEMANTIC for item in items)
    assert all(item.id != stale.entity_id for item in items)

    runbooks, _, _ = await search.search(
        principal(org),
        query="rollback",
        mode=SearchMode.SEMANTIC,
        result_type=SearchResultType.RUNBOOK,
        service_id=None,
        incident_id=None,
        status=None,
        offset=0,
        limit=25,
    )
    assert len(runbooks) == 2
    assert all(item.type == SearchResultType.RUNBOOK for item in runbooks)


async def test_semantic_search_applies_service_and_incident_filters() -> None:
    org = uuid4()
    records, incident_id, service_id = fixtures(org)
    candidates = [
        SemanticSearchCandidate(record.result.id, record.result.type, 0.8) for record in records
    ]
    search = SearchService(
        InMemorySearchRepository(records), FakeEmbeddings(), FakeSemanticStore(candidates)
    )
    items, _, _ = await search.search(
        principal(org),
        query="latency remediation",
        mode=SearchMode.SEMANTIC,
        result_type=None,
        service_id=service_id,
        incident_id=incident_id,
        status="resolved",
        offset=0,
        limit=25,
    )
    assert items
    assert all(item.related_incident_id == incident_id for item in items)


async def test_semantic_outage_explicit_fallback_and_no_fallback_error() -> None:
    org = uuid4()
    records, _incident_id, _service_id = fixtures(org)
    search = SearchService(
        InMemorySearchRepository(records),
        FakeEmbeddings(),
        FakeSemanticStore([], unavailable=True),
    )
    items, _, mode = await search.search(
        principal(org),
        query="rollback",
        mode=SearchMode.SEMANTIC,
        fallback=True,
        result_type=None,
        service_id=None,
        incident_id=None,
        status=None,
        offset=0,
        limit=25,
    )
    assert items and mode == RetrievalMode.KEYWORD_FALLBACK
    assert all(item.retrieval_mode == RetrievalMode.KEYWORD_FALLBACK for item in items)

    with pytest.raises(SemanticRetrievalUnavailableError):
        await search.search(
            principal(org),
            query="rollback",
            mode=SearchMode.SEMANTIC,
            fallback=False,
            result_type=None,
            service_id=None,
            incident_id=None,
            status=None,
            offset=0,
            limit=25,
        )


async def test_qdrant_semantic_query_always_filters_organization() -> None:
    org = uuid4()
    entity_id = uuid4()
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "result": [
                    {
                        "score": 0.91,
                        "payload": {"entity_id": str(entity_id)},
                    }
                ]
            },
        )

    store = QdrantVectorStore("http://qdrant:6333", 2, transport=httpx.MockTransport(handler))
    try:
        candidates = await store.search(
            org, [0.2, 0.8], result_type=SearchResultType.RUNBOOK, limit=10
        )
    finally:
        await store.aclose()
    assert candidates == [SemanticSearchCandidate(entity_id, SearchResultType.RUNBOOK, 0.91)]
    payload = json.loads(requests[0].content)
    assert payload["filter"]["must"] == [{"key": "organization_id", "match": {"value": str(org)}}]
    assert requests[0].url.path == "/collections/runbooks/points/search"


async def test_empty_search_validation() -> None:
    search = SearchService(InMemorySearchRepository([]))
    with pytest.raises(InvalidSearchError):
        await search.search(
            principal(uuid4()),
            query="  ",
            result_type=None,
            service_id=None,
            incident_id=None,
            status=None,
            offset=0,
            limit=25,
        )
    with pytest.raises(InvalidSearchError):
        await search.search(
            principal(uuid4()),
            query="  ",
            mode=SearchMode.SEMANTIC,
            result_type=SearchResultType.INCIDENT,
            service_id=None,
            incident_id=None,
            status=None,
            offset=0,
            limit=25,
        )


async def test_search_route_validation_and_authentication(client: AsyncClient) -> None:
    assert (await client.get("/api/v1/search?q=rollback")).status_code == 401
    app.dependency_overrides[get_current_principal] = lambda: principal(uuid4())
    try:
        empty = await client.get("/api/v1/search")
        bounded = await client.get("/api/v1/search?q=rollback&limit=101")
    finally:
        app.dependency_overrides.clear()
    assert empty.status_code == 400
    assert bounded.status_code == 422


async def test_semantic_route_returns_clear_503_without_fallback(client: AsyncClient) -> None:
    org = uuid4()
    search = SearchService(
        InMemorySearchRepository([]),
        FakeEmbeddings(),
        FakeSemanticStore([], unavailable=True),
    )
    app.dependency_overrides[get_current_principal] = lambda: principal(org)
    app.dependency_overrides[get_search_service] = lambda: search
    try:
        response = await client.get("/api/v1/search?q=rollback&mode=semantic&fallback=false")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 503
    assert response.json()["code"] == "semantic_search_unavailable"


async def test_semantic_quota_exhaustion_falls_back_or_returns_429(client: AsyncClient) -> None:
    org = uuid4()
    records, _incident_id, _service_id = fixtures(org)

    class ExhaustedQuota:
        async def consume(self, _organization_id: UUID, _user_id: UUID) -> None:
            raise SemanticSearchQuotaExceededError(
                "Semantic search minute rate limit exceeded.", retry_after_seconds=42.0
            )

    search = SearchService(
        InMemorySearchRepository(records),
        FakeEmbeddings(),
        FakeSemanticStore([]),
        semantic_quota=ExhaustedQuota(),
    )
    items, _, mode = await search.search(
        principal(org),
        query="rollback",
        mode=SearchMode.SEMANTIC,
        fallback=True,
        result_type=None,
        service_id=None,
        incident_id=None,
        status=None,
        offset=0,
        limit=25,
    )
    assert items and mode == RetrievalMode.KEYWORD_FALLBACK

    kw_items, _, kw_mode = await search.search(
        principal(org),
        query="rollback",
        mode=SearchMode.KEYWORD,
        result_type=None,
        service_id=None,
        incident_id=None,
        status=None,
        offset=0,
        limit=25,
    )
    assert kw_items and kw_mode == RetrievalMode.KEYWORD

    app.dependency_overrides[get_current_principal] = lambda: principal(org)
    app.dependency_overrides[get_search_service] = lambda: search
    try:
        limited = await client.get("/api/v1/search?q=rollback&mode=semantic&fallback=false")
    finally:
        app.dependency_overrides.clear()
    assert limited.status_code == 429
    assert limited.json()["code"] == "rate_limit_exceeded"
    assert limited.headers["retry-after"] == "42"


async def test_provider_budget_failure_preserves_keyword_fallback(client: AsyncClient) -> None:
    org = uuid4()
    records, _incident_id, _service_id = fixtures(org)

    class FailingEmbeddings(FakeEmbeddings):
        async def embed_query(self, text: str) -> list[float]:
            del text
            raise EmbeddingProviderUnavailableError("Budget check unavailable")

    class BudgetExceededEmbeddings(FakeEmbeddings):
        async def embed_query(self, text: str) -> list[float]:
            del text
            raise EmbeddingQuotaExceededError("Daily budget exhausted", retry_after_seconds=120.0)

    search = SearchService(
        InMemorySearchRepository(records),
        FailingEmbeddings(),
        FakeSemanticStore([]),
    )
    items, _, mode = await search.search(
        principal(org),
        query="rollback",
        mode=SearchMode.SEMANTIC,
        fallback=True,
        result_type=None,
        service_id=None,
        incident_id=None,
        status=None,
        offset=0,
        limit=25,
    )
    assert items and mode == RetrievalMode.KEYWORD_FALLBACK

    app.dependency_overrides[get_current_principal] = lambda: principal(org)
    app.dependency_overrides[get_search_service] = lambda: SearchService(
        InMemorySearchRepository(records),
        BudgetExceededEmbeddings(),
        FakeSemanticStore([]),
    )
    try:
        limited = await client.get("/api/v1/search?q=rollback&mode=semantic&fallback=false")
    finally:
        app.dependency_overrides.clear()
    assert limited.status_code == 429
    assert limited.headers["retry-after"] == "120"
