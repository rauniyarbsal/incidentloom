from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse

from signalops.domain.ai import AIGenerationStatus
from signalops.interfaces.api.ai_schemas import AIGenerationResponse, IncidentArtifactResponse
from signalops.interfaces.api.dependencies import (
    AIServiceDependency,
    PrincipalDependency,
    limit_ai_generation,
    require_demo_ai_generation_enabled,
)

router = APIRouter(tags=["AI investigation briefings"])


@router.post(
    "/incidents/{incident_id}/briefings",
    response_model=AIGenerationResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def request_briefing(
    incident_id: UUID,
    principal: PrincipalDependency,
    service: AIServiceDependency,
    _rate_limit: Annotated[None, Depends(limit_ai_generation)],
    _demo_policy: Annotated[None, Depends(require_demo_ai_generation_enabled)],
) -> AIGenerationResponse:
    return AIGenerationResponse.from_domain(await service.request_briefing(principal, incident_id))


@router.get("/ai/generations/{generation_id}", response_model=AIGenerationResponse)
async def get_generation(
    generation_id: UUID, principal: PrincipalDependency, service: AIServiceDependency
) -> AIGenerationResponse:
    return AIGenerationResponse.from_domain(await service.get_generation(principal, generation_id))


@router.get("/ai/generations/{generation_id}/stream")
async def stream_generation(
    generation_id: UUID, principal: PrincipalDependency, service: AIServiceDependency
) -> StreamingResponse:
    async def events() -> AsyncIterator[str]:
        previous = None
        yield _event("metadata", {"generationId": str(generation_id)})
        for _ in range(160):
            generation = await service.get_generation(principal, generation_id)
            if generation.status != previous:
                yield _event("status", {"status": generation.status.value})
                previous = generation.status
            if generation.status == AIGenerationStatus.COMPLETED:
                for citation in generation.citations:
                    yield _event(
                        "citation",
                        AIGenerationResponse.from_domain(generation).model_dump(
                            mode="json", by_alias=True
                        )["citations"][generation.citations.index(citation)],
                    )
                for warning in generation.warnings:
                    yield _event("warning", {"message": warning})
                yield _event(
                    "complete",
                    AIGenerationResponse.from_domain(generation).model_dump(
                        mode="json", by_alias=True
                    ),
                )
                return
            if generation.status in {AIGenerationStatus.FAILED, AIGenerationStatus.CANCELLED}:
                yield _event(
                    "error",
                    {"status": generation.status.value, "message": generation.error_message},
                )
                return
            await asyncio.sleep(0.75)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/ai/generations/{generation_id}/cancel", response_model=AIGenerationResponse)
async def cancel_generation(
    generation_id: UUID, principal: PrincipalDependency, service: AIServiceDependency
) -> AIGenerationResponse:
    return AIGenerationResponse.from_domain(await service.cancel(principal, generation_id))


@router.post(
    "/ai/generations/{generation_id}/accept",
    response_model=IncidentArtifactResponse,
    status_code=status.HTTP_201_CREATED,
)
async def accept_generation(
    generation_id: UUID, principal: PrincipalDependency, service: AIServiceDependency
) -> IncidentArtifactResponse:
    return IncidentArtifactResponse.from_domain(await service.accept(principal, generation_id))


@router.get("/incidents/{incident_id}/artifacts", response_model=list[IncidentArtifactResponse])
async def list_artifacts(
    incident_id: UUID, principal: PrincipalDependency, service: AIServiceDependency
) -> list[IncidentArtifactResponse]:
    return [
        IncidentArtifactResponse.from_domain(item)
        for item in await service.list_artifacts(principal, incident_id)
    ]


def _event(name: str, payload: object) -> str:
    return f"event: {name}\ndata: {json.dumps(payload)}\n\n"
