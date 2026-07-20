from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from signalops.domain.search import SearchMode, SearchResultType
from signalops.interfaces.api.dependencies import (
    PrincipalDependency,
    SearchServiceDependency,
    limit_search_request,
)
from signalops.interfaces.api.search_schemas import SearchResponse, SearchResultResponse

router = APIRouter(prefix="/search", tags=["investigation search"])


@router.get("", response_model=SearchResponse)
async def search(
    principal: PrincipalDependency,
    search_service: SearchServiceDependency,
    _rate_limit: Annotated[None, Depends(limit_search_request)],
    q: Annotated[str | None, Query(max_length=500)] = None,
    mode: SearchMode = SearchMode.KEYWORD,
    fallback: bool = True,
    result_type: Annotated[SearchResultType | None, Query(alias="type")] = None,
    service_id: Annotated[UUID | None, Query(alias="serviceId")] = None,
    incident_id: Annotated[UUID | None, Query(alias="incidentId")] = None,
    status: Annotated[str | None, Query(max_length=40)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> SearchResponse:
    items, total, retrieval_mode = await search_service.search(
        principal,
        query=q,
        mode=mode,
        fallback=fallback,
        result_type=result_type,
        service_id=service_id,
        incident_id=incident_id,
        status=status,
        offset=offset,
        limit=limit,
    )
    return SearchResponse(
        items=[SearchResultResponse.from_domain(item) for item in items],
        retrieval_mode=retrieval_mode,
        total=total,
        offset=offset,
        limit=limit,
    )
