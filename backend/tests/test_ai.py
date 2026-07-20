from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from signalops.application.ai import AIService
from signalops.domain.ai import (
    AIBriefingContext,
    AICitation,
    AICitationSourceType,
    AIGeneration,
    AIGenerationKind,
    AIGenerationStatus,
    AIProviderResult,
    AISource,
    IncidentArtifact,
)
from signalops.domain.identity import AuthorizationError, Principal, Role
from signalops.infrastructure.ai_providers import (
    DeterministicAIProvider,
    DisabledAIProvider,
)
from signalops.interfaces.api.dependencies import get_ai_service, get_current_principal
from signalops.interfaces.api.main import app


def principal(org: UUID, role: Role = Role.RESPONDER) -> Principal:
    return Principal(
        uuid4(), org, uuid4(), "responder@example.com", "Responder", "AI Org", "ai-org", role
    )


def context(incident_id: UUID) -> AIBriefingContext:
    evidence_id, timeline_id, runbook_id = uuid4(), uuid4(), uuid4()
    return AIBriefingContext(
        incident_id,
        {
            "number": 42,
            "title": "Authentication timeout",
            "description": "Token validation requests exceeded latency objectives.",
            "impact": "Users could not sign in.",
            "severity": "sev2",
            "status": "investigating",
        },
        [
            AISource(
                AICitationSourceType.INCIDENT,
                incident_id,
                "INC-42",
                "Authentication timeout",
                f"/incidents/{incident_id}",
                1.0,
            ),
            AISource(
                AICitationSourceType.EVIDENCE,
                evidence_id,
                "Evidence · timeout log",
                "Upstream validation timed out",
                f"/incidents/{incident_id}#evidence",
                0.9,
            ),
            AISource(
                AICitationSourceType.TIMELINE_EVENT,
                timeline_id,
                "Timeline · decision",
                "Paused identity rollout",
                f"/incidents/{incident_id}#timeline",
                0.8,
            ),
            AISource(
                AICitationSourceType.RUNBOOK,
                runbook_id,
                "Runbook · Identity failures",
                "Validate issuer health before rollback",
                f"/runbooks/{runbook_id}",
                0.7,
            ),
        ],
        {"timelineCount": 1, "evidenceCount": 1, "runbookCount": 1},
    )


class InMemoryAIRepository:
    def __init__(self, org: UUID, incident_id: UUID) -> None:
        self.org = org
        self.incident_id = incident_id
        self.generation: AIGeneration | None = None
        self.artifacts: list[IncidentArtifact] = []
        self.valid_citations: list[AICitation] = []
        self.incident_status = "investigating"

    async def incident_exists(self, organization_id: UUID, incident_id: UUID) -> bool:
        return organization_id == self.org and incident_id == self.incident_id

    async def create_generation(
        self,
        organization_id: UUID,
        incident_id: UUID,
        requested_by_user_id: UUID,
        *,
        prompt_version: str,
        provider: str,
        model: str,
    ) -> AIGeneration:
        now = datetime.now(UTC)
        self.generation = AIGeneration(
            uuid4(),
            organization_id,
            incident_id,
            requested_by_user_id,
            AIGenerationKind.INCIDENT_BRIEFING,
            AIGenerationStatus.QUEUED,
            prompt_version,
            provider,
            model,
            None,
            None,
            None,
            None,
            [],
            None,
            [],
            now,
            None,
            None,
        )
        return self.generation

    async def get_generation(
        self, organization_id: UUID, generation_id: UUID
    ) -> AIGeneration | None:
        if self.generation and organization_id == self.org and self.generation.id == generation_id:
            return self.generation
        return None

    async def mark_running(self, organization_id: UUID, generation_id: UUID) -> AIGeneration | None:
        item = await self.get_generation(organization_id, generation_id)
        if not item or item.status != AIGenerationStatus.QUEUED:
            return None
        self.generation = replace(
            item, status=AIGenerationStatus.RUNNING, started_at=datetime.now(UTC)
        )
        return self.generation

    async def load_context(
        self, organization_id: UUID, generation_id: UUID
    ) -> AIBriefingContext | None:
        return (
            context(self.incident_id)
            if await self.get_generation(organization_id, generation_id)
            else None
        )

    async def complete_generation(
        self,
        organization_id: UUID,
        generation_id: UUID,
        result: AIProviderResult,
        citations: list[AISource],
        latency_ms: int,
    ) -> AIGeneration | None:
        item = await self.get_generation(organization_id, generation_id)
        assert item
        now = datetime.now(UTC)
        self.valid_citations = [
            AICitation(
                uuid4(),
                source.source_type,
                source.source_id,
                source.citation_label,
                source.excerpt,
                source.relevance_score,
                source.entity_url,
                now,
            )
            for source in citations
        ]
        self.generation = replace(
            item,
            status=AIGenerationStatus.COMPLETED,
            draft_content=result.content,
            warnings=result.warnings,
            input_token_count=result.input_token_count,
            output_token_count=result.output_token_count,
            latency_ms=latency_ms,
            completed_at=now,
        )
        return self.generation

    async def fail_generation(
        self, organization_id: UUID, generation_id: UUID, error: str
    ) -> AIGeneration | None:
        item = await self.get_generation(organization_id, generation_id)
        assert item
        self.generation = replace(
            item,
            status=AIGenerationStatus.FAILED,
            error_message=error,
            completed_at=datetime.now(UTC),
        )
        return self.generation

    async def cancel_generation(
        self, organization_id: UUID, generation_id: UUID
    ) -> AIGeneration | None:
        item = await self.get_generation(organization_id, generation_id)
        if not item:
            return None
        self.generation = replace(
            item, status=AIGenerationStatus.CANCELLED, completed_at=datetime.now(UTC)
        )
        return self.generation

    async def accept_generation(
        self, organization_id: UUID, generation_id: UUID, accepted_by_user_id: UUID
    ) -> IncidentArtifact | None:
        item = await self.get_generation(organization_id, generation_id)
        if not item or not item.draft_content or self.artifacts:
            return None
        now = datetime.now(UTC)
        artifact = IncidentArtifact(
            uuid4(),
            self.incident_id,
            "ai_briefing",
            "Accepted AI investigation briefing",
            item.draft_content,
            generation_id,
            accepted_by_user_id,
            now,
            now,
            1,
        )
        self.artifacts.append(artifact)
        return artifact

    async def list_artifacts(
        self, organization_id: UUID, incident_id: UUID
    ) -> list[IncidentArtifact]:
        return (
            self.artifacts
            if organization_id == self.org and incident_id == self.incident_id
            else []
        )

    async def list_valid_citations(
        self, organization_id: UUID, generation_id: UUID, *, published_runbooks_only: bool
    ) -> list[AICitation]:
        return self.valid_citations if organization_id == self.org else []


class FailingProvider:
    name = "failing"
    model = "test"

    async def generate(self, context: AIBriefingContext) -> AIProviderResult:
        raise RuntimeError("provider outage")


async def test_create_worker_complete_accept_and_no_incident_mutation() -> None:
    org, incident_id = uuid4(), uuid4()
    repo = InMemoryAIRepository(org, incident_id)
    actor = principal(org)
    service = AIService(repo, DeterministicAIProvider(), prompt_version="v1")
    generation = await service.request_briefing(actor, incident_id)
    assert generation.status == AIGenerationStatus.QUEUED
    await service.process_generation(org, generation.id)
    completed = await service.get_generation(actor, generation.id)
    assert completed.status == AIGenerationStatus.COMPLETED
    assert completed.draft_content
    assert set(completed.draft_content) >= {
        "executiveSummary",
        "technicalSummary",
        "currentStatus",
        "openQuestions",
        "suggestedNextSteps",
        "citations",
    }
    assert completed.citations
    artifact = await service.accept(actor, generation.id)
    assert artifact.accepted_generation_id == generation.id
    assert repo.incident_status == "investigating"


async def test_provider_failure_and_disabled_provider_mark_failed() -> None:
    for provider in (FailingProvider(), DisabledAIProvider()):
        org, incident_id = uuid4(), uuid4()
        repo = InMemoryAIRepository(org, incident_id)
        actor = principal(org)
        service = AIService(repo, provider, prompt_version="v1")
        generation = await service.request_briefing(actor, incident_id)
        await service.process_generation(org, generation.id)
        failed = await service.get_generation(actor, generation.id)
        assert failed.status == AIGenerationStatus.FAILED
        assert failed.error_message


async def test_permissions_cancel_org_isolation_and_citation_validation() -> None:
    org, incident_id = uuid4(), uuid4()
    repo = InMemoryAIRepository(org, incident_id)
    service = AIService(repo, DeterministicAIProvider(), prompt_version="v1")
    with pytest.raises(AuthorizationError):
        await service.request_briefing(principal(org, Role.VIEWER), incident_id)
    actor = principal(org)
    generation = await service.request_briefing(actor, incident_id)
    cancelled = await service.cancel(actor, generation.id)
    assert cancelled.status == AIGenerationStatus.CANCELLED
    assert await repo.get_generation(uuid4(), generation.id) is None
    repo.valid_citations = []
    visible = await service.get_generation(actor, generation.id)
    assert visible.citations == []


async def test_polling_and_sse_completed_behavior(client: AsyncClient) -> None:
    org, incident_id = uuid4(), uuid4()
    repo = InMemoryAIRepository(org, incident_id)
    actor = principal(org)
    service = AIService(repo, DeterministicAIProvider(), prompt_version="v1")
    generation = await service.request_briefing(actor, incident_id)
    await service.process_generation(org, generation.id)
    app.dependency_overrides[get_current_principal] = lambda: actor
    app.dependency_overrides[get_ai_service] = lambda: service
    try:
        polling = await client.get(f"/api/v1/ai/generations/{generation.id}")
        stream = await client.get(f"/api/v1/ai/generations/{generation.id}/stream")
    finally:
        app.dependency_overrides.clear()
    assert polling.status_code == 200 and polling.json()["status"] == "completed"
    assert stream.status_code == 200
    assert "event: complete" in stream.text and "event: citation" in stream.text


async def test_ai_routes_reject_unauthenticated(client: AsyncClient) -> None:
    assert (await client.post(f"/api/v1/incidents/{uuid4()}/briefings")).status_code == 401
    assert (await client.get(f"/api/v1/ai/generations/{uuid4()}")).status_code == 401
