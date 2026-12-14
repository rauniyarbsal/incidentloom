from __future__ import annotations

from typing import Protocol
from uuid import UUID

from signalops.domain.search import (
    SearchResult,
    SearchResultType,
    SemanticSearchCandidate,
)


class SearchRepository(Protocol):
    async def search(
        self,
        organization_id: UUID,
        *,
        query: str | None,
        result_type: SearchResultType | None,
        service_id: UUID | None,
        incident_id: UUID | None,
        status: str | None,
        published_runbooks_only: bool,
        offset: int,
        limit: int,
    ) -> tuple[list[SearchResult], int]: ...

    async def hydrate_semantic(
        self,
        organization_id: UUID,
        candidates: list[SemanticSearchCandidate],
        *,
        service_id: UUID | None,
        incident_id: UUID | None,
        status: str | None,
        published_runbooks_only: bool,
        offset: int,
        limit: int,
    ) -> tuple[list[SearchResult], int]: ...


class SemanticSearchStore(Protocol):
    async def search(
        self,
        organization_id: UUID,
        vector: list[float],
        *,
        result_type: SearchResultType | None,
        limit: int,
    ) -> list[SemanticSearchCandidate]: ...


class SemanticSearchQuota(Protocol):
    async def consume(self, organization_id: UUID, user_id: UUID) -> None: ...
