from __future__ import annotations

from dataclasses import replace
from uuid import UUID

from signalops.application.authentication import AuthenticationService
from signalops.application.search_ports import (
    SearchRepository,
    SemanticSearchQuota,
    SemanticSearchStore,
)
from signalops.application.semantic_ports import EmbeddingProvider
from signalops.domain.identity import Capability, Principal, Role
from signalops.domain.search import (
    InvalidSearchError,
    RetrievalMode,
    SearchMode,
    SearchResult,
    SearchResultType,
    SemanticRetrievalUnavailableError,
    SemanticSearchQuotaExceededError,
)
from signalops.domain.semantic import EmbeddingProviderUnavailableError, EmbeddingQuotaExceededError


class SearchService:
    def __init__(
        self,
        repository: SearchRepository,
        embeddings: EmbeddingProvider | None = None,
        semantic_store: SemanticSearchStore | None = None,
        semantic_quota: SemanticSearchQuota | None = None,
    ) -> None:
        self._repository = repository
        self._embeddings = embeddings
        self._semantic_store = semantic_store
        self._semantic_quota = semantic_quota

    async def search(
        self,
        principal: Principal,
        *,
        query: str | None,
        mode: SearchMode = SearchMode.KEYWORD,
        fallback: bool = True,
        result_type: SearchResultType | None,
        service_id: UUID | None,
        incident_id: UUID | None,
        status: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[SearchResult], int, RetrievalMode]:
        AuthenticationService.require(principal, Capability.VIEW_INCIDENTS)
        normalized_query = query.strip() if query else None
        normalized_status = status.strip().lower() if status else None
        if mode == SearchMode.SEMANTIC and not normalized_query:
            raise InvalidSearchError("Semantic search requires a non-empty query")
        if not any((normalized_query, result_type, service_id, incident_id, normalized_status)):
            raise InvalidSearchError("A query or at least one filter is required")
        if mode == SearchMode.SEMANTIC:
            try:
                return await self._semantic_search(
                    principal,
                    query=normalized_query or "",
                    result_type=result_type,
                    service_id=service_id,
                    incident_id=incident_id,
                    status=normalized_status,
                    offset=offset,
                    limit=limit,
                )
            except SemanticRetrievalUnavailableError:
                if not fallback:
                    raise
                items, total = await self._keyword_search(
                    principal,
                    query=normalized_query,
                    result_type=result_type,
                    service_id=service_id,
                    incident_id=incident_id,
                    status=normalized_status,
                    offset=offset,
                    limit=limit,
                )
                return (
                    [
                        replace(item, retrieval_mode=RetrievalMode.KEYWORD_FALLBACK)
                        for item in items
                    ],
                    total,
                    RetrievalMode.KEYWORD_FALLBACK,
                )
        items, total = await self._keyword_search(
            principal,
            query=normalized_query,
            result_type=result_type,
            service_id=service_id,
            incident_id=incident_id,
            status=normalized_status,
            offset=offset,
            limit=limit,
        )
        return items, total, RetrievalMode.KEYWORD

    async def _keyword_search(
        self,
        principal: Principal,
        *,
        query: str | None,
        result_type: SearchResultType | None,
        service_id: UUID | None,
        incident_id: UUID | None,
        status: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[SearchResult], int]:
        return await self._repository.search(
            principal.organization_id,
            query=query,
            result_type=result_type,
            service_id=service_id,
            incident_id=incident_id,
            status=status,
            published_runbooks_only=principal.role != Role.ADMIN,
            offset=offset,
            limit=limit,
        )

    async def _semantic_search(
        self,
        principal: Principal,
        *,
        query: str,
        result_type: SearchResultType | None,
        service_id: UUID | None,
        incident_id: UUID | None,
        status: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[SearchResult], int, RetrievalMode]:
        if not self._embeddings or not self._semantic_store:
            raise SemanticRetrievalUnavailableError("Semantic retrieval is not configured")
        try:
            if self._semantic_quota is not None:
                await self._semantic_quota.consume(principal.organization_id, principal.user_id)
            vector = await self._embeddings.embed_query(query)
            candidates = await self._semantic_store.search(
                principal.organization_id,
                vector,
                result_type=result_type,
                limit=min(max((offset + limit) * 4, 100), 500),
            )
        except SemanticRetrievalUnavailableError:
            raise
        except EmbeddingQuotaExceededError as exc:
            raise SemanticSearchQuotaExceededError(
                str(exc), retry_after_seconds=exc.retry_after_seconds
            ) from exc
        except EmbeddingProviderUnavailableError as exc:
            raise SemanticRetrievalUnavailableError(str(exc)) from exc
        except Exception as exc:
            raise SemanticRetrievalUnavailableError("Semantic retrieval is unavailable") from exc
        items, total = await self._repository.hydrate_semantic(
            principal.organization_id,
            candidates,
            service_id=service_id,
            incident_id=incident_id,
            status=status,
            published_runbooks_only=principal.role != Role.ADMIN,
            offset=offset,
            limit=limit,
        )
        return items, total, RetrievalMode.SEMANTIC
