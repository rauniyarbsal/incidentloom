from __future__ import annotations

from uuid import NAMESPACE_URL, UUID, uuid5

import httpx
import structlog

from signalops.domain.search import (
    SearchResultType,
    SemanticRetrievalUnavailableError,
    SemanticSearchCandidate,
)
from signalops.domain.semantic import SemanticDocument, SemanticEntityType

logger = structlog.get_logger()
FILTERABLE_PAYLOAD_FIELDS = ("organization_id", "entity_id", "embedding_version")


class QdrantVectorStore:
    def __init__(
        self,
        base_url: str,
        dimensions: int,
        timeout_seconds: float = 10,
        transport: httpx.AsyncBaseTransport | None = None,
        api_key: str | None = None,
        embedding_version: str | None = None,
    ) -> None:
        self._dimensions = dimensions
        self._embedding_version = embedding_version
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=timeout_seconds,
            transport=transport,
            headers={"api-key": api_key} if api_key else None,
        )
        self._ensured: set[str] = set()

    async def ensure_collection(self, collection: str) -> None:
        if collection in self._ensured:
            return
        response = await self._client.get(f"/collections/{collection}")
        if response.status_code == 404:
            response = await self._client.put(
                f"/collections/{collection}",
                json={"vectors": {"size": self._dimensions, "distance": "Cosine"}},
            )
            _raise_for_status_with_response_body(response)
        else:
            _raise_for_status_with_response_body(response)
            _validate_collection_dimensions(collection, response.json(), self._dimensions)
        await self._ensure_payload_indexes(collection)
        self._ensured.add(collection)

    async def _ensure_payload_indexes(self, collection: str) -> None:
        for field_name in FILTERABLE_PAYLOAD_FIELDS:
            response = await self._client.put(
                f"/collections/{collection}/index",
                params={"wait": "true"},
                json={"field_name": field_name, "field_schema": "keyword"},
            )
            _raise_for_status_with_response_body(response)

    async def replace_entity(
        self,
        document: SemanticDocument,
        chunks: list[str],
        vectors: list[list[float]],
        embedding_version: str,
    ) -> None:
        collection = document.entity_type.collection
        await self.ensure_collection(collection)
        identity_filter = {
            "must": [
                {
                    "key": "organization_id",
                    "match": {"value": str(document.organization_id)},
                },
                {"key": "entity_id", "match": {"value": str(document.entity_id)}},
            ]
        }
        delete_response = await self._client.post(
            f"/collections/{collection}/points/delete",
            params={"wait": "true"},
            json={"filter": identity_filter},
        )
        _raise_for_status_with_response_body(delete_response)
        points = []
        for index, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True)):
            point_id = uuid5(
                NAMESPACE_URL,
                f"signalops:{document.organization_id}:{document.entity_type.value}:"
                f"{document.entity_id}:{embedding_version}:{index}",
            )
            points.append(
                {
                    "id": str(point_id),
                    "vector": vector,
                    "payload": {
                        "organization_id": str(document.organization_id),
                        "entity_type": document.entity_type.value,
                        "entity_id": str(document.entity_id),
                        "service_id": str(document.service_id) if document.service_id else None,
                        "incident_id": str(document.incident_id) if document.incident_id else None,
                        "metadata": document.metadata,
                        "embedding_version": embedding_version,
                        "chunk_index": index,
                        "text": chunk,
                    },
                }
            )
        upsert_response = await self._client.put(
            f"/collections/{collection}/points",
            params={"wait": "true"},
            json={"points": points},
        )
        upsert_response.raise_for_status()

    async def search(
        self,
        organization_id: UUID,
        vector: list[float],
        *,
        result_type: SearchResultType | None,
        limit: int,
    ) -> list[SemanticSearchCandidate]:
        entity_types = [_entity_type(result_type)] if result_type else list(SemanticEntityType)
        if len(vector) != self._dimensions:
            raise SemanticRetrievalUnavailableError("Query vector dimensions do not match store")
        candidates: list[SemanticSearchCandidate] = []
        must_filters: list[dict[str, object]] = [
            {
                "key": "organization_id",
                "match": {"value": str(organization_id)},
            }
        ]
        if self._embedding_version is not None:
            must_filters.append(
                {
                    "key": "embedding_version",
                    "match": {"value": self._embedding_version},
                }
            )
        try:
            for entity_type in entity_types:
                response = await self._client.post(
                    f"/collections/{entity_type.collection}/points/search",
                    json={
                        "vector": vector,
                        "filter": {"must": must_filters},
                        "limit": limit,
                        "with_payload": True,
                    },
                )
                response.raise_for_status()
                for point in response.json().get("result", []):
                    payload = point.get("payload") or {}
                    point_version = payload.get("embedding_version")
                    if (
                        self._embedding_version is not None
                        and point_version is not None
                        and point_version != self._embedding_version
                    ):
                        continue
                    entity_id = payload.get("entity_id")
                    if not entity_id:
                        continue
                    candidates.append(
                        SemanticSearchCandidate(
                            UUID(entity_id),
                            _result_type(entity_type),
                            float(point.get("score") or 0),
                        )
                    )
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            raise SemanticRetrievalUnavailableError("The semantic index is unavailable") from exc
        candidates.sort(key=lambda item: item.score, reverse=True)
        return candidates[:limit]

    async def delete_organization(self, organization_id: UUID) -> None:
        for collection in {item.collection for item in SemanticEntityType}:
            existing = await self._client.get(f"/collections/{collection}")
            if existing.status_code == 404:
                continue
            existing.raise_for_status()
            await self._ensure_payload_indexes(collection)
            self._ensured.add(collection)
            response = await self._client.post(
                f"/collections/{collection}/points/delete",
                params={"wait": "true"},
                json={
                    "filter": {
                        "must": [
                            {
                                "key": "organization_id",
                                "match": {"value": str(organization_id)},
                            }
                        ]
                    }
                },
            )
            _raise_for_status_with_response_body(response)

    async def aclose(self) -> None:
        await self._client.aclose()


def _entity_type(result_type: SearchResultType) -> SemanticEntityType:
    return {
        SearchResultType.RUNBOOK: SemanticEntityType.RUNBOOK,
        SearchResultType.EVIDENCE: SemanticEntityType.EVIDENCE,
        SearchResultType.TIMELINE_EVENT: SemanticEntityType.TIMELINE,
        SearchResultType.INCIDENT: SemanticEntityType.INCIDENT,
        SearchResultType.SERVICE: SemanticEntityType.SERVICE,
    }[result_type]


def _result_type(entity_type: SemanticEntityType) -> SearchResultType:
    return {
        SemanticEntityType.RUNBOOK: SearchResultType.RUNBOOK,
        SemanticEntityType.EVIDENCE: SearchResultType.EVIDENCE,
        SemanticEntityType.TIMELINE: SearchResultType.TIMELINE_EVENT,
        SemanticEntityType.INCIDENT: SearchResultType.INCIDENT,
        SemanticEntityType.SERVICE: SearchResultType.SERVICE,
    }[entity_type]


def _validate_collection_dimensions(
    collection: str, payload: object, expected_dimensions: int
) -> None:
    if not isinstance(payload, dict):
        return
    result = payload.get("result")
    if not isinstance(result, dict):
        return
    config = result.get("config")
    if not isinstance(config, dict):
        return
    params = config.get("params")
    if not isinstance(params, dict):
        return
    vectors = params.get("vectors")
    if isinstance(vectors, dict) and "size" in vectors:
        actual = int(vectors["size"])
        if actual != expected_dimensions:
            raise ValueError(
                f"Qdrant collection '{collection}' vector size {actual} does not match "
                f"configured embedding dimensions {expected_dimensions}"
            )


def _raise_for_status_with_response_body(response: httpx.Response) -> None:
    if response.is_error:
        logger.error(
            "qdrant_request_failed",
            method=response.request.method,
            url=str(response.request.url),
            status_code=response.status_code,
            response_body=response.text,
        )
    response.raise_for_status()
