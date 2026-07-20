from __future__ import annotations

import json
from uuid import UUID

import httpx

from signalops.application.ai_ports import AIProvider
from signalops.domain.ai import (
    AIBriefingContext,
    AIProviderResult,
    AIProviderUnavailableError,
    AISource,
)
from signalops.infrastructure.settings import Settings

PROMPT_VERSION = "incident-briefing-v1"
SYSTEM_PROMPT = """You create human-reviewed incident briefing drafts.
Use only supplied context and cite claims using supplied source IDs.
Clearly state uncertainty, never invent facts, never claim certain root cause,
and never prescribe dangerous operational actions as certainty.
Return JSON with the required briefing sections and citedSourceIds."""


class DeterministicAIProvider:
    name = "deterministic"
    model = "incidentloom-local-briefing-v1"

    async def generate(self, context: AIBriefingContext) -> AIProviderResult:
        incident = context.incident
        sources = context.sources
        by_type: dict[str, list[AISource]] = {}
        for source in sources:
            by_type.setdefault(source.source_type.value, []).append(source)
        timeline = by_type.get("timeline_event", [])[:5]
        evidence = by_type.get("evidence", [])[:5]
        runbooks = by_type.get("runbook", [])[:4]
        related = by_type.get("related_incident", [])[:4]
        factors = [source.excerpt for source in evidence[:3]] or [
            "Available evidence does not yet identify contributing factors."
        ]
        content = {
            "executiveSummary": (
                f"Draft briefing for {incident['title']}. Current status is "
                f"{incident['status']} with severity {incident['severity']}."
            ),
            "technicalSummary": incident.get("description")
            or incident.get("impact")
            or "Technical impact has not been fully documented.",
            "currentStatus": (
                f"Incident status: {incident['status']}. Impact: "
                f"{incident.get('impact') or 'not documented'}."
            ),
            "likelyContributingFactors": factors,
            "timelineHighlights": [item.excerpt for item in timeline],
            "evidenceSummary": [item.excerpt for item in evidence],
            "relevantRunbooks": [item.citation_label for item in runbooks],
            "relatedIncidents": [item.citation_label for item in related],
            "openQuestions": [
                "Which observations are confirmed versus still hypotheses?",
                "What additional evidence would disprove the leading explanations?",
            ],
            "suggestedNextSteps": [
                "Validate the draft against cited evidence before acting.",
                "Record new observations and decisions in the incident timeline.",
            ],
            "citations": [str(source.source_id) for source in sources[:16]],
        }
        return AIProviderResult(
            content,
            ["This is an AI-assisted draft and may be incomplete or incorrect."],
            [source.source_id for source in sources[:16]],
        )


class DisabledAIProvider:
    name = "disabled"
    model = "unconfigured"

    async def generate(self, context: AIBriefingContext) -> AIProviderResult:
        raise AIProviderUnavailableError("AI briefing provider is disabled or unconfigured")


class OpenAICompatibleProvider:
    name = "openai"

    def __init__(self, settings: Settings) -> None:
        self.model = settings.ai_openai_model
        self._client = httpx.AsyncClient(
            base_url=settings.ai_openai_base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {settings.ai_openai_api_key}"},
            timeout=settings.ai_timeout_seconds,
        )

    async def generate(self, context: AIBriefingContext) -> AIProviderResult:
        payload = {
            "incident": context.incident,
            "sources": [
                {
                    "sourceId": str(source.source_id),
                    "sourceType": source.source_type.value,
                    "citationLabel": source.citation_label,
                    "excerpt": source.excerpt,
                }
                for source in context.sources
            ],
            "retrievalMetadata": context.retrieval_metadata,
        }
        response = await self._client.post(
            "/chat/completions",
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": json.dumps(payload)},
                ],
                "response_format": {"type": "json_object"},
            },
        )
        response.raise_for_status()
        body = response.json()
        parsed = json.loads(body["choices"][0]["message"]["content"])
        cited = [UUID(value) for value in parsed.pop("citedSourceIds", [])]
        usage = body.get("usage") or {}
        return AIProviderResult(
            parsed,
            ["This is an AI-assisted draft and requires human review."],
            cited,
            usage.get("prompt_tokens"),
            usage.get("completion_tokens"),
        )

    async def aclose(self) -> None:
        await self._client.aclose()


def create_ai_provider(settings: Settings) -> AIProvider:
    if settings.ai_provider == "openai":
        return OpenAICompatibleProvider(settings)
    if settings.ai_provider == "disabled":
        return DisabledAIProvider()
    return DeterministicAIProvider()
