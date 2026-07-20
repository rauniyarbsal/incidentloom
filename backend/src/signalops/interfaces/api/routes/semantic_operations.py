from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from signalops.domain.semantic import SemanticEntityType, SemanticIndexStatus
from signalops.interfaces.api.dependencies import (
    PrincipalDependency,
    SemanticOperationsDependency,
)
from signalops.interfaces.api.semantic_schemas import (
    SemanticIndexRecordResponse,
    SemanticIndexStatusResponse,
    SemanticIndexSummaryResponse,
)

router = APIRouter(prefix="/operations/semantic-index", tags=["operations"])


@router.get("", response_model=SemanticIndexStatusResponse)
async def semantic_index_status(
    principal: PrincipalDependency,
    service: SemanticOperationsDependency,
    status: SemanticIndexStatus | None = None,
    entity_type: Annotated[SemanticEntityType | None, Query(alias="entityType")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> SemanticIndexStatusResponse:
    records, total, summaries = await service.status(
        principal,
        status=status,
        entity_type=entity_type,
        offset=offset,
        limit=limit,
    )
    failed = sum(item.failed for item in summaries)
    pending = sum(item.pending for item in summaries)
    rebuild_status = "attention" if failed else "processing" if pending else "idle"
    return SemanticIndexStatusResponse(
        items=[SemanticIndexRecordResponse.from_domain(item) for item in records],
        summaries=[SemanticIndexSummaryResponse.from_domain(item) for item in summaries],
        rebuild_status=rebuild_status,
        total=total,
        offset=offset,
        limit=limit,
    )


@router.post("/{entity_type}/{entity_id}/retry", response_model=SemanticIndexRecordResponse)
async def retry_semantic_index(
    entity_type: SemanticEntityType,
    entity_id: UUID,
    principal: PrincipalDependency,
    service: SemanticOperationsDependency,
) -> SemanticIndexRecordResponse:
    return SemanticIndexRecordResponse.from_domain(
        await service.retry(principal, entity_type, entity_id)
    )
