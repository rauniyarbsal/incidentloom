from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from signalops.application.ai import AIService
from signalops.application.ai_ports import AIRetriever
from signalops.domain.ai import (
    AIBriefingContext,
    AICitation,
    AICitationSourceType,
    AIConflictError,
    AIGeneration,
    AIGenerationKind,
    AIGenerationStatus,
    AIProviderResult,
    AIProviderUnavailableError,
    AIQuotaExceededError,
    AISource,
    IncidentArtifact,
    sanitize_ai_error,
)
from signalops.domain.identity import AuthorizationError, Principal, Role
from signalops.infrastructure.ai_providers import (
    BRIEFING_JSON_SCHEMA,
    DeterministicAIProvider,
    DisabledAIProvider,
    OpenAICompatibleProvider,
    create_ai_provider,
)
from signalops.infrastructure.database.models import (
    AIGenerationModel,
    IncidentModel,
    OrganizationModel,
    OutboxEventModel,
    UserModel,
)
from signalops.infrastructure.rate_limits import RedisAIBudgetGuard
from signalops.infrastructure.repositories.ai import SqlAlchemyAIRepository
from signalops.infrastructure.settings import Settings
from signalops.interfaces.api.dependencies import (
    get_ai_service,
    get_current_principal,
    limit_ai_generation,
)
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
        if (
            self.generation
            and self.generation.organization_id == organization_id
            and self.generation.incident_id == incident_id
            and self.generation.status in {AIGenerationStatus.QUEUED, AIGenerationStatus.RUNNING}
        ):
            raise AIConflictError(
                "An investigation briefing generation is already queued or running "
                "for this incident"
            )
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

    async def recover_stale_running(
        self, organization_id: UUID, generation_id: UUID, stale_before: datetime, error: str
    ) -> AIGeneration | None:
        item = await self.get_generation(organization_id, generation_id)
        if (
            not item
            or item.status != AIGenerationStatus.RUNNING
            or item.started_at is None
            or item.started_at > stale_before
        ):
            return None
        self.generation = replace(
            item,
            status=AIGenerationStatus.FAILED,
            error_message=error,
            completed_at=datetime.now(UTC),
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
        if not item or item.status != AIGenerationStatus.RUNNING:
            return None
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
        if not item or item.status != AIGenerationStatus.RUNNING:
            return None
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


def groq_settings(**changes: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "ai_provider": "openai",
        "ai_openai_api_key": "gsk_test_secret_token_value",
        "ai_openai_model": "openai/gpt-oss-20b",
        "ai_openai_base_url": "https://api.groq.com/openai/v1",
        "ai_openai_max_completion_tokens": 900,
        "ai_openai_max_context_chars": 8000,
        "ai_openai_reasoning_effort": "low",
        "ai_openai_rpm_limit": 20,
        "ai_openai_tpm_limit": 8000,
        "ai_openai_rpd_limit": 500,
    }
    values.update(changes)
    return Settings(**values)  # type: ignore[arg-type]


def valid_briefing_payload(cited_ids: list[str]) -> dict[str, object]:
    return {
        "executiveSummary": "Token validation timeouts disrupted user sign-ins.",
        "technicalSummary": "Upstream issuer latency spiked above configured timeouts.",
        "currentStatus": "Investigating after halting the identity rollout.",
        "likelyContributingFactors": ["Identity rollout increased issuer latency."],
        "timelineHighlights": ["Paused identity rollout during investigation."],
        "evidenceSummary": ["Upstream validation logs recorded timeout errors."],
        "relevantRunbooks": ["Validate issuer health before rollback."],
        "relatedIncidents": [],
        "openQuestions": ["Did upstream issuer error rate return to baseline?"],
        "suggestedNextSteps": ["Verify issuer latency metrics before closing."],
        "citedSourceIds": cited_ids,
    }


async def test_groq_provider_builds_strict_schema_and_parses_usage() -> None:
    org_incident = uuid4()
    ctx = context(org_incident)
    captured: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url == httpx.URL("https://api.groq.com/openai/v1/chat/completions")
        assert request.headers["Authorization"] == "Bearer gsk_test_secret_token_value"
        body = json.loads(request.content.decode())
        captured.append(body)
        payload = valid_briefing_payload(
            [str(ctx.sources[0].source_id), str(ctx.sources[1].source_id)]
        )
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(payload)}}],
                "usage": {
                    "prompt_tokens": 520,
                    "completion_tokens": 310,
                    "completion_tokens_details": {"reasoning_tokens": 18},
                },
            },
        )

    provider = OpenAICompatibleProvider(
        groq_settings(), transport=httpx.MockTransport(handler), max_retries=0
    )
    try:
        result = await provider.generate(ctx)
    finally:
        await provider.aclose()

    assert captured[0]["model"] == "openai/gpt-oss-20b"
    assert captured[0]["max_completion_tokens"] == 900
    assert captured[0]["reasoning_effort"] == "low"
    assert captured[0]["include_reasoning"] is False
    assert captured[0]["response_format"] == {
        "type": "json_schema",
        "json_schema": {
            "name": "incident_briefing",
            "strict": True,
            "schema": BRIEFING_JSON_SCHEMA,
        },
    }
    messages = captured[0]["messages"]
    assert isinstance(messages, list)
    assert "untrusted operational data" in messages[0]["content"]
    assert result.input_token_count == 520
    assert result.output_token_count == 310
    assert result.cited_source_ids == [ctx.sources[0].source_id, ctx.sources[1].source_id]
    assert "executiveSummary" in result.content


async def test_groq_provider_rejects_invalid_section_types_and_truncation() -> None:
    ctx = context(uuid4())
    bad_payloads: list[dict[str, object]] = [
        {"executiveSummary": "missing everything else", "citedSourceIds": []},
        {
            **valid_briefing_payload([]),
            "executiveSummary": ["should be string"],
        },
        {
            **valid_briefing_payload([]),
            "openQuestions": "should be list",
        },
        {
            **valid_briefing_payload([]),
            "unexpectedField": "extra",
        },
    ]
    for bad in bad_payloads:
        provider = OpenAICompatibleProvider(
            groq_settings(),
            transport=httpx.MockTransport(
                lambda _req, data=bad: httpx.Response(
                    200,
                    json={
                        "choices": [
                            {"finish_reason": "stop", "message": {"content": json.dumps(data)}}
                        ]
                    },
                )
            ),
            max_retries=0,
        )
        try:
            with pytest.raises(AIProviderUnavailableError):
                await provider.generate(ctx)
        finally:
            await provider.aclose()

    truncated_provider = OpenAICompatibleProvider(
        groq_settings(),
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(
                200,
                json={"choices": [{"finish_reason": "length", "message": {"content": "{}"}}]},
            )
        ),
        max_retries=0,
    )
    try:
        with pytest.raises(AIProviderUnavailableError, match="token limit"):
            await truncated_provider.generate(ctx)
    finally:
        await truncated_provider.aclose()


async def test_invalid_and_unauthorized_citations_fail_before_persistence() -> None:
    org, incident_id = uuid4(), uuid4()
    ctx = context(incident_id)
    foreign_id = str(uuid4())

    for bad_cited in (["not-a-uuid"], [foreign_id]):
        provider = OpenAICompatibleProvider(
            groq_settings(),
            transport=httpx.MockTransport(
                lambda _req, cited=bad_cited: httpx.Response(
                    200,
                    json={
                        "choices": [
                            {
                                "finish_reason": "stop",
                                "message": {"content": json.dumps(valid_briefing_payload(cited))},
                            }
                        ]
                    },
                )
            ),
            max_retries=0,
        )
        try:
            with pytest.raises(AIProviderUnavailableError):
                await provider.generate(ctx)
        finally:
            await provider.aclose()

    class UnauthorizedCitationProvider:
        name = "openai"
        model = "openai/gpt-oss-20b"

        async def generate(self, context: AIBriefingContext) -> AIProviderResult:
            content = valid_briefing_payload([])
            content.pop("citedSourceIds")
            return AIProviderResult(content, [], [uuid4()])

    repo = InMemoryAIRepository(org, incident_id)
    actor = principal(org)
    service = AIService(repo, UnauthorizedCitationProvider(), prompt_version="v1")
    generation = await service.request_briefing(actor, incident_id)
    await service.process_generation(org, generation.id)
    failed = await service.get_generation(actor, generation.id)
    assert failed.status == AIGenerationStatus.FAILED
    assert failed.draft_content is None
    assert failed.citations == []
    assert "unauthorized source IDs" in (failed.error_message or "")


async def test_bounded_context_and_provider_budget_enforcement() -> None:
    incident_id = uuid4()
    sources = [
        AISource(
            AICitationSourceType.EVIDENCE,
            uuid4(),
            f"Evidence {idx}",
            f"Excerpt number {idx} " + ("x" * 500),
            f"/incidents/{incident_id}#evidence",
        )
        for idx in range(15)
    ]
    ctx = AIBriefingContext(
        incident_id,
        {"number": 9, "title": "Large incident", "severity": "sev1", "status": "investigating"},
        sources,
        {},
    )
    captured_payloads: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        user_msg = body["messages"][1]["content"]
        embedded_json = json.loads(user_msg.split("\n\n", 1)[1])
        captured_payloads.append(embedded_json)
        first_id = embedded_json["sources"][0]["sourceId"]
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps(valid_briefing_payload([first_id]))},
                    }
                ]
            },
        )

    provider = OpenAICompatibleProvider(
        groq_settings(ai_openai_max_context_chars=2400),
        transport=httpx.MockTransport(handler),
        max_retries=0,
    )
    try:
        result = await provider.generate(ctx)
    finally:
        await provider.aclose()

    assert len(captured_payloads[0]["sources"]) < len(sources)  # type: ignore[arg-type]
    assert captured_payloads[0]["retrievalMetadata"]["contextTruncated"] is True  # type: ignore[index]
    assert len(result.cited_source_ids) == 1

    # Request exceeding TPM budget is rejected before hitting the HTTP transport
    called = False

    def should_not_call(_req: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200)

    class FakeBudgetRedis:
        def __init__(self) -> None:
            self.counts: dict[str, int] = {}

        async def eval(self, _script: str, _numkeys: int, *args: object) -> list[int]:
            rpd_key, rpm_key, tpm_key = str(args[0]), str(args[1]), str(args[2])
            rpd_limit = int(str(args[3]))
            rpm_limit = int(str(args[4]))
            tpm_limit = int(str(args[5]))
            reqs, tokens = int(str(args[6])), int(str(args[7]))
            if self.counts.get(rpd_key, 0) + reqs > rpd_limit:
                return [0, 1]
            if self.counts.get(rpm_key, 0) + reqs > rpm_limit:
                return [0, 2]
            if self.counts.get(tpm_key, 0) + tokens > tpm_limit:
                return [0, 3]
            self.counts[rpd_key] = self.counts.get(rpd_key, 0) + reqs
            self.counts[rpm_key] = self.counts.get(rpm_key, 0) + reqs
            self.counts[tpm_key] = self.counts.get(tpm_key, 0) + tokens
            return [1, 0]

    budget = RedisAIBudgetGuard(
        FakeBudgetRedis(),  # type: ignore[arg-type]
        provider="openai",
        rpm_limit=10,
        tpm_limit=1000,
        rpd_limit=100,
    )
    budgeted_provider = OpenAICompatibleProvider(
        groq_settings(ai_openai_max_completion_tokens=1100),
        transport=httpx.MockTransport(should_not_call),
        budget_guard=budget,
        max_retries=0,
    )
    try:
        with pytest.raises(AIQuotaExceededError):
            await budgeted_provider.generate(ctx)
    finally:
        await budgeted_provider.aclose()
    assert called is False


async def test_provider_retries_auth_and_credential_redaction() -> None:
    ctx = context(uuid4())
    attempts = 0
    sleeps: list[float] = []

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)

    def transient_then_ok(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, headers={"Retry-After": "1"})
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": json.dumps(
                                valid_briefing_payload([str(ctx.sources[0].source_id)])
                            )
                        },
                    }
                ]
            },
        )

    provider = OpenAICompatibleProvider(
        groq_settings(),
        transport=httpx.MockTransport(transient_then_ok),
        max_retries=1,
        max_retry_after_seconds=2.0,
        sleep_fn=fake_sleep,
    )
    try:
        result = await provider.generate(ctx)
    finally:
        await provider.aclose()
    assert attempts == 2
    assert sleeps == [1.0]
    assert result.cited_source_ids == [ctx.sources[0].source_id]

    auth_attempts = 0

    def unauthorized(_req: httpx.Request) -> httpx.Response:
        nonlocal auth_attempts
        auth_attempts += 1
        return httpx.Response(401, json={"error": {"message": "bad gsk_secret"}})

    auth_provider = OpenAICompatibleProvider(
        groq_settings(), transport=httpx.MockTransport(unauthorized), max_retries=1
    )
    try:
        with pytest.raises(AIProviderUnavailableError, match="authentication failed"):
            await auth_provider.generate(ctx)
    finally:
        await auth_provider.aclose()
    assert auth_attempts == 1

    redacted = sanitize_ai_error(
        "Failed with Authorization: Bearer gsk_live_abc123456789 and sk-proj123456789",
        secrets=("gsk_live_abc123456789",),
    )
    assert "gsk_live_abc123456789" not in redacted
    assert "sk-proj123456789" not in redacted


async def test_concurrent_duplicate_generation_and_stale_running_recovery(
    client: AsyncClient,
) -> None:
    org, incident_id = uuid4(), uuid4()
    repo = InMemoryAIRepository(org, incident_id)
    actor = principal(org)
    service = AIService(repo, DeterministicAIProvider(), prompt_version="v1")

    results = await asyncio.gather(
        service.request_briefing(actor, incident_id),
        service.request_briefing(actor, incident_id),
        return_exceptions=True,
    )
    assert sum(1 for item in results if isinstance(item, AIGeneration)) == 1
    assert sum(1 for item in results if isinstance(item, AIConflictError)) == 1

    # API route maps AIConflictError -> 409 Conflict and AIQuotaExceededError -> 429 w/ Retry-After
    app.dependency_overrides[get_current_principal] = lambda: actor
    app.dependency_overrides[get_ai_service] = lambda: service
    try:
        conflict = await client.post(f"/api/v1/incidents/{incident_id}/briefings")
    finally:
        app.dependency_overrides.clear()
    assert conflict.status_code == 409

    async def raise_quota() -> None:
        raise AIQuotaExceededError("AI briefing daily quota exceeded.", retry_after_seconds=120.0)

    app.dependency_overrides[get_current_principal] = lambda: actor
    app.dependency_overrides[get_ai_service] = lambda: service
    app.dependency_overrides[limit_ai_generation] = raise_quota
    try:
        limited = await client.post(f"/api/v1/incidents/{incident_id}/briefings")
    finally:
        app.dependency_overrides.clear()
    assert limited.status_code == 429
    assert limited.headers["Retry-After"] == "120"

    # Stale running generation is atomically failed on redelivery without re-calling provider
    calls = 0

    class CountingProvider:
        name = "openai"
        model = "openai/gpt-oss-20b"

        async def generate(self, context: AIBriefingContext) -> AIProviderResult:
            nonlocal calls
            calls += 1
            raise AssertionError("Should not invoke provider on stale running recovery")

    assert repo.generation is not None
    repo.generation = replace(
        repo.generation,
        status=AIGenerationStatus.RUNNING,
        started_at=datetime.now(UTC) - timedelta(seconds=300),
    )
    recovery_service = AIService(
        repo, CountingProvider(), prompt_version="v1", stale_running_after_seconds=60.0
    )
    await recovery_service.process_generation(org, repo.generation.id)
    recovered = await recovery_service.get_generation(actor, repo.generation.id)
    assert recovered.status == AIGenerationStatus.FAILED
    assert "interrupted" in (recovered.error_message or "")
    assert calls == 0

    # SqlAlchemyAIRepository translates partial unique index IntegrityError -> AIConflictError
    mock_session = AsyncMock()
    mock_session.add = lambda *_a, **_kw: None
    mock_session.commit.side_effect = IntegrityError(
        "INSERT INTO ai_generations ...",
        {},
        Exception(
            'duplicate key value violates unique constraint "uq_ai_generations_active_incident"'
        ),
    )
    sql_repo = SqlAlchemyAIRepository(mock_session)
    with pytest.raises(AIConflictError, match="already queued or running"):
        await sql_repo.create_generation(
            org,
            incident_id,
            actor.user_id,
            prompt_version="v1",
            provider="openai",
            model="openai/gpt-oss-20b",
        )
    mock_session.rollback.assert_awaited_once()


async def test_semantic_degradation_still_completes_briefing_with_warning() -> None:
    class DegradedRetriever(AIRetriever):
        async def retrieve(self, _org: UUID, context: AIBriefingContext) -> list[AISource]:
            context.retrieval_metadata["semanticUnavailable"] = "EmbeddingQuotaExceededError"
            return []

    org, incident_id = uuid4(), uuid4()
    repo = InMemoryAIRepository(org, incident_id)
    actor = principal(org)
    service = AIService(
        repo,
        DeterministicAIProvider(),
        prompt_version="v1",
        retriever=DegradedRetriever(),
    )
    generation = await service.request_briefing(actor, incident_id)
    await service.process_generation(org, generation.id)
    completed = await service.get_generation(actor, generation.id)
    assert completed.status == AIGenerationStatus.COMPLETED
    assert any("Semantic retrieval was unavailable" in warning for warning in completed.warnings)
    assert isinstance(create_ai_provider(groq_settings()), OpenAICompatibleProvider)


async def test_non_groq_openai_compatibility_and_retry_token_accounting() -> None:
    ctx = context(uuid4())
    captured_bodies: list[dict[str, object]] = []
    reserved_tokens: list[int] = []

    class RecordingBudget:
        async def authorize(self, *, estimated_tokens: int, request_count: int = 1) -> None:
            del request_count
            reserved_tokens.append(estimated_tokens)

    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        captured_bodies.append(json.loads(request.content.decode()))
        if attempts == 1:
            return httpx.Response(503)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": json.dumps(
                                valid_briefing_payload([str(ctx.sources[0].source_id)])
                            )
                        },
                    }
                ]
            },
        )

    async def noop_sleep(_delay: float) -> None:
        return None

    openai_settings = groq_settings(
        ai_openai_model="gpt-4.1-mini",
        ai_openai_base_url="https://api.openai.com/v1",
        ai_openai_max_completion_tokens=700,
    )
    provider = OpenAICompatibleProvider(
        openai_settings,
        transport=httpx.MockTransport(handler),
        budget_guard=RecordingBudget(),
        max_retries=1,
        sleep_fn=noop_sleep,
    )
    try:
        result = await provider.generate(ctx)
    finally:
        await provider.aclose()

    assert "reasoning_effort" not in captured_bodies[0]
    assert "include_reasoning" not in captured_bodies[0]
    assert captured_bodies[0]["max_completion_tokens"] == 700
    assert result.cited_source_ids == [ctx.sources[0].source_id]
    # Budget guard reserved full serialized schema+prompt+completion tokens per attempt (2 attempts)
    serialized_schema_chars = len(json.dumps(captured_bodies[0]))
    assert len(reserved_tokens) == 2
    assert reserved_tokens[0] == reserved_tokens[1]
    assert reserved_tokens[0] > 700 + serialized_schema_chars // 4


async def test_active_running_untouched_and_late_completion_after_cancel_ignored() -> None:
    org, incident_id = uuid4(), uuid4()
    repo = InMemoryAIRepository(org, incident_id)
    actor = principal(org)

    class CancellingMidFlightProvider:
        name = "openai"
        model = "openai/gpt-oss-20b"

        async def generate(self, ctx: AIBriefingContext) -> AIProviderResult:
            # Verify an actively running generation is NOT failed by concurrent delivery
            assert repo.generation is not None
            await AIService(
                repo, self, prompt_version="v1", stale_running_after_seconds=60.0
            ).process_generation(org, repo.generation.id)
            assert repo.generation.status == AIGenerationStatus.RUNNING

            # Cancel generation while provider call is in-flight
            await AIService(repo, self, prompt_version="v1").cancel(actor, repo.generation.id)
            payload = valid_briefing_payload([str(ctx.sources[0].source_id)])
            payload.pop("citedSourceIds")
            return AIProviderResult(payload, [], [ctx.sources[0].source_id])

    service = AIService(
        repo,
        CancellingMidFlightProvider(),
        prompt_version="v1",
        stale_running_after_seconds=60.0,
    )
    generation = await service.request_briefing(actor, incident_id)
    await service.process_generation(org, generation.id)
    final = await service.get_generation(actor, generation.id)
    assert final.status == AIGenerationStatus.CANCELLED
    assert final.draft_content is None
    assert final.citations == []


async def test_postgres_concurrent_active_generation_and_lifecycle(client: AsyncClient) -> None:
    settings = Settings(_env_file=None)
    engine = create_async_engine(settings.database_url)
    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        try:
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        except Exception as exc:
            pytest.skip(
                f"PostgreSQL unavailable for integration concurrency check: {type(exc).__name__}"
            )

        org_id, user_id, incident_id = uuid4(), uuid4(), uuid4()
        try:
            async with session_maker() as setup_session:
                setup_session.add(
                    OrganizationModel(
                        id=org_id,
                        slug=f"pg-conc-{org_id.hex[:8]}",
                        name="Concurrency Test Org",
                    )
                )
                setup_session.add(
                    UserModel(
                        id=user_id,
                        email=f"pg-user-{user_id.hex[:8]}@example.com",
                        display_name="PG Tester",
                        password_hash="not-used-in-test",
                        is_active=True,
                    )
                )
                await setup_session.flush()
                setup_session.add(
                    IncidentModel(
                        id=incident_id,
                        organization_id=org_id,
                        number=9901,
                        title="Concurrent briefing guard test",
                        severity="sev2",
                        status="investigating",
                        started_at=datetime.now(UTC),
                        detected_at=datetime.now(UTC),
                        created_by_user_id=user_id,
                    )
                )
                await setup_session.commit()

            async def attempt_create() -> AIGeneration:
                async with session_maker() as session:
                    repo = SqlAlchemyAIRepository(session)
                    return await repo.create_generation(
                        org_id,
                        incident_id,
                        user_id,
                        prompt_version="v1",
                        provider="openai",
                        model="openai/gpt-oss-20b",
                    )

            outcomes = await asyncio.gather(
                attempt_create(), attempt_create(), return_exceptions=True
            )
            created = [item for item in outcomes if isinstance(item, AIGeneration)]
            conflicts = [item for item in outcomes if isinstance(item, AIConflictError)]
            assert len(created) == 1
            assert len(conflicts) == 1

            async with session_maker() as verify_session:
                gen_count = await verify_session.scalar(
                    select(func.count())
                    .select_from(AIGenerationModel)
                    .where(
                        AIGenerationModel.organization_id == org_id,
                        AIGenerationModel.incident_id == incident_id,
                    )
                )
                outbox_count = await verify_session.scalar(
                    select(func.count())
                    .select_from(OutboxEventModel)
                    .where(
                        OutboxEventModel.organization_id == org_id,
                        OutboxEventModel.event_type == "ai.briefing_requested",
                    )
                )
                assert gen_count == 1
                assert outbox_count == 1

                # Route-level HTTP 409 check while generation is active
                actor = Principal(
                    user_id,
                    org_id,
                    uuid4(),
                    "pg-user@example.com",
                    "PG Tester",
                    "Concurrency Test Org",
                    "pg-conc",
                    Role.RESPONDER,
                )
                app.dependency_overrides[get_current_principal] = lambda: actor
                app.dependency_overrides[get_ai_service] = lambda: AIService(
                    SqlAlchemyAIRepository(verify_session),
                    DeterministicAIProvider(),
                    prompt_version="v1",
                )
                try:
                    conflict_response = await client.post(
                        f"/api/v1/incidents/{incident_id}/briefings"
                    )
                finally:
                    app.dependency_overrides.clear()
                assert conflict_response.status_code == 409

                # Active running stays untouched; stale threshold fails cleanly
                repo = SqlAlchemyAIRepository(verify_session)
                running = await repo.mark_running(org_id, created[0].id)
                assert running is not None
                assert running.started_at is not None
                untouched = await repo.recover_stale_running(
                    org_id,
                    running.id,
                    running.started_at - timedelta(seconds=5),
                    "should not trigger",
                )
                assert untouched is None
                recovered = await repo.recover_stale_running(
                    org_id,
                    running.id,
                    running.started_at + timedelta(seconds=5),
                    "stale test recovery",
                )
                assert recovered is not None
                assert recovered.status == AIGenerationStatus.FAILED

                # Subsequent generation succeeds once prior generation reached terminal state
                next_gen = await repo.create_generation(
                    org_id,
                    incident_id,
                    user_id,
                    prompt_version="v1",
                    provider="openai",
                    model="openai/gpt-oss-20b",
                )
                assert next_gen.status == AIGenerationStatus.QUEUED
        finally:
            async with session_maker() as cleanup_session:
                incident = await cleanup_session.scalar(
                    select(IncidentModel).where(IncidentModel.id == incident_id)
                )
                if incident is not None:
                    await cleanup_session.delete(incident)
                org = await cleanup_session.scalar(
                    select(OrganizationModel).where(OrganizationModel.id == org_id)
                )
                if org is not None:
                    await cleanup_session.delete(org)
                user = await cleanup_session.scalar(
                    select(UserModel).where(UserModel.id == user_id)
                )
                if user is not None:
                    await cleanup_session.delete(user)
                await cleanup_session.commit()
    finally:
        await engine.dispose()
