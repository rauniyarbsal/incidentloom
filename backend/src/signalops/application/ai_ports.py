from __future__ import annotations

from typing import Protocol
from uuid import UUID

from signalops.domain.ai import (
    AIBriefingContext,
    AICitation,
    AIGeneration,
    AIProviderResult,
    AISource,
    IncidentArtifact,
)


class AIProvider(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def model(self) -> str: ...

    async def generate(self, context: AIBriefingContext) -> AIProviderResult: ...


class AIRetriever(Protocol):
    async def retrieve(
        self, organization_id: UUID, context: AIBriefingContext
    ) -> list[AISource]: ...


class AIRepository(Protocol):
    async def incident_exists(self, organization_id: UUID, incident_id: UUID) -> bool: ...
    async def create_generation(
        self,
        organization_id: UUID,
        incident_id: UUID,
        requested_by_user_id: UUID,
        *,
        prompt_version: str,
        provider: str,
        model: str,
    ) -> AIGeneration: ...
    async def get_generation(
        self, organization_id: UUID, generation_id: UUID
    ) -> AIGeneration | None: ...
    async def mark_running(
        self, organization_id: UUID, generation_id: UUID
    ) -> AIGeneration | None: ...
    async def load_context(
        self, organization_id: UUID, generation_id: UUID
    ) -> AIBriefingContext | None: ...
    async def complete_generation(
        self,
        organization_id: UUID,
        generation_id: UUID,
        result: AIProviderResult,
        citations: list[AISource],
        latency_ms: int,
    ) -> AIGeneration | None: ...
    async def fail_generation(
        self, organization_id: UUID, generation_id: UUID, error: str
    ) -> AIGeneration | None: ...
    async def cancel_generation(
        self, organization_id: UUID, generation_id: UUID
    ) -> AIGeneration | None: ...
    async def accept_generation(
        self,
        organization_id: UUID,
        generation_id: UUID,
        accepted_by_user_id: UUID,
    ) -> IncidentArtifact | None: ...
    async def list_artifacts(
        self, organization_id: UUID, incident_id: UUID
    ) -> list[IncidentArtifact]: ...
    async def list_valid_citations(
        self,
        organization_id: UUID,
        generation_id: UUID,
        *,
        published_runbooks_only: bool,
    ) -> list[AICitation]: ...
