from __future__ import annotations

from dataclasses import replace
from time import perf_counter
from typing import ClassVar
from uuid import UUID

import structlog

from signalops.application.ai_ports import AIProvider, AIRepository, AIRetriever
from signalops.application.authentication import AuthenticationService
from signalops.domain.ai import (
    AIConflictError,
    AIGeneration,
    AIGenerationStatus,
    AINotFoundError,
    IncidentArtifact,
)
from signalops.domain.identity import Capability, Principal, Role


class AIService:
    _REQUIRED_SECTIONS: ClassVar[set[str]] = {
        "executiveSummary",
        "technicalSummary",
        "currentStatus",
        "likelyContributingFactors",
        "timelineHighlights",
        "evidenceSummary",
        "relevantRunbooks",
        "relatedIncidents",
        "openQuestions",
        "suggestedNextSteps",
    }

    def __init__(
        self,
        repository: AIRepository,
        provider: AIProvider,
        *,
        prompt_version: str,
        retriever: AIRetriever | None = None,
    ) -> None:
        self._repository = repository
        self._provider = provider
        self._prompt_version = prompt_version
        self._retriever = retriever

    async def request_briefing(self, principal: Principal, incident_id: UUID) -> AIGeneration:
        AuthenticationService.require(principal, Capability.MANAGE_INCIDENTS)
        if not await self._repository.incident_exists(principal.organization_id, incident_id):
            raise AINotFoundError("Incident not found")
        return await self._repository.create_generation(
            principal.organization_id,
            incident_id,
            principal.user_id,
            prompt_version=self._prompt_version,
            provider=self._provider.name,
            model=self._provider.model,
        )

    async def get_generation(self, principal: Principal, generation_id: UUID) -> AIGeneration:
        AuthenticationService.require(principal, Capability.VIEW_INCIDENTS)
        generation = await self._repository.get_generation(principal.organization_id, generation_id)
        if not generation:
            raise AINotFoundError("AI generation not found")
        if principal.role == Role.VIEWER and generation.status != AIGenerationStatus.COMPLETED:
            AuthenticationService.require(principal, Capability.RESPOND)
        citations = await self._repository.list_valid_citations(
            principal.organization_id,
            generation_id,
            published_runbooks_only=principal.role != Role.ADMIN,
        )
        return replace(generation, citations=citations)

    async def cancel(self, principal: Principal, generation_id: UUID) -> AIGeneration:
        generation = await self.get_generation(principal, generation_id)
        if principal.role != Role.ADMIN and generation.requested_by_user_id != principal.user_id:
            AuthenticationService.require(principal, Capability.MANAGE_ORGANIZATION)
        if generation.status not in {AIGenerationStatus.QUEUED, AIGenerationStatus.RUNNING}:
            raise AIConflictError("Only queued or running generations can be cancelled")
        cancelled = await self._repository.cancel_generation(
            principal.organization_id, generation_id
        )
        if not cancelled:
            raise AIConflictError("Generation could not be cancelled")
        return cancelled

    async def accept(self, principal: Principal, generation_id: UUID) -> IncidentArtifact:
        AuthenticationService.require(principal, Capability.MANAGE_INCIDENTS)
        generation = await self.get_generation(principal, generation_id)
        if generation.status != AIGenerationStatus.COMPLETED or not generation.draft_content:
            raise AIConflictError("Only a completed draft can be accepted")
        artifact = await self._repository.accept_generation(
            principal.organization_id, generation_id, principal.user_id
        )
        if not artifact:
            raise AIConflictError("The generation was already accepted or changed")
        return artifact

    async def list_artifacts(
        self, principal: Principal, incident_id: UUID
    ) -> list[IncidentArtifact]:
        AuthenticationService.require(principal, Capability.VIEW_INCIDENTS)
        if not await self._repository.incident_exists(principal.organization_id, incident_id):
            raise AINotFoundError("Incident not found")
        return await self._repository.list_artifacts(principal.organization_id, incident_id)

    async def process_generation(self, organization_id: UUID, generation_id: UUID) -> None:
        generation = await self._repository.mark_running(organization_id, generation_id)
        if not generation:
            return
        started = perf_counter()
        try:
            context = await self._repository.load_context(organization_id, generation_id)
            if not context:
                raise AINotFoundError("Generation context is no longer available")
            if self._retriever:
                semantic_sources = await self._retriever.retrieve(organization_id, context)
                existing = {source.source_id for source in context.sources}
                context = replace(
                    context,
                    sources=[
                        *context.sources,
                        *(
                            source
                            for source in semantic_sources
                            if source.source_id not in existing
                        ),
                    ],
                )
            result = await self._provider.generate(context)
            missing_sections = self._REQUIRED_SECTIONS.difference(result.content)
            if missing_sections:
                missing = ", ".join(sorted(missing_sections))
                raise ValueError(f"AI provider response is missing required sections: {missing}")
            allowed = {source.source_id: source for source in context.sources}
            cited_ids = dict.fromkeys(result.cited_source_ids)
            citations = [allowed[source_id] for source_id in cited_ids if source_id in allowed]
            if not citations:
                result = replace(
                    result,
                    warnings=[
                        *result.warnings,
                        "No provider citations could be validated; review this draft carefully.",
                    ],
                )
            await self._repository.complete_generation(
                organization_id,
                generation_id,
                result,
                citations,
                int((perf_counter() - started) * 1000),
            )
            structlog.get_logger().info(
                "ai_generation_completed",
                generation_id=str(generation_id),
                organization_id=str(organization_id),
                provider=self._provider.name,
                model=self._provider.model,
                latency_ms=int((perf_counter() - started) * 1000),
                input_token_count=result.input_token_count,
                output_token_count=result.output_token_count,
                citation_count=len(citations),
            )
        except Exception as exc:
            await self._repository.fail_generation(
                organization_id, generation_id, f"{type(exc).__name__}: {exc}"
            )
            structlog.get_logger().error(
                "ai_generation_failed",
                generation_id=str(generation_id),
                organization_id=str(organization_id),
                provider=self._provider.name,
                latency_ms=int((perf_counter() - started) * 1000),
                error_type=type(exc).__name__,
            )
