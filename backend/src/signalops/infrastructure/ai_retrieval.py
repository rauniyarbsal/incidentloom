from __future__ import annotations

from uuid import UUID

from signalops.application.ai_ports import AIRetriever
from signalops.application.search_ports import SearchRepository, SemanticSearchStore
from signalops.application.semantic_ports import EmbeddingProvider
from signalops.domain.ai import (
    AIBriefingContext,
    AICitationSourceType,
    AISource,
    AISourceOrigin,
    AISourceOwnership,
)
from signalops.domain.search import SearchResult, SearchResultType


class SemanticAIRetriever(AIRetriever):
    def __init__(
        self,
        embeddings: EmbeddingProvider,
        store: SemanticSearchStore,
        repository: SearchRepository,
    ) -> None:
        self._embeddings = embeddings
        self._store = store
        self._repository = repository

    async def retrieve(self, organization_id: UUID, context: AIBriefingContext) -> list[AISource]:
        incident = context.incident
        query = " ".join(
            str(value)
            for value in [
                incident.get("title"),
                incident.get("description"),
                incident.get("impact"),
            ]
            if value
        )
        if not query.strip():
            return []
        try:
            vector = await self._embeddings.embed_query(query)
            candidates = await self._store.search(
                organization_id, vector, result_type=None, limit=50
            )
            results, _ = await self._repository.hydrate_semantic(
                organization_id,
                candidates,
                service_id=None,
                incident_id=None,
                status=None,
                published_runbooks_only=context.retrieval_metadata.get("requesterRole") != "admin",
                offset=0,
                limit=10,
            )
        except Exception as exc:
            context.retrieval_metadata["semanticUnavailable"] = type(exc).__name__
            return []
        context.retrieval_metadata["semanticResultCount"] = len(results)
        return [self._to_source(context, item) for item in results]

    @staticmethod
    def _to_source(context: AIBriefingContext, item: SearchResult) -> AISource:
        base_label = item.citation_label or f"Semantic {item.type.value.replace('_', ' ')}"
        if item.type in {SearchResultType.SERVICE, SearchResultType.RUNBOOK}:
            ownership = AISourceOwnership.SHARED_KNOWLEDGE
            owner_ref = None
        elif (
            item.related_incident_id is not None and item.related_incident_id == context.incident_id
        ):
            ownership = AISourceOwnership.TARGET_INCIDENT
            raw_ref = context.incident.get("reference")
            fallback_num = context.incident.get("number")
            owner_ref = item.related_incident_reference or (
                str(raw_ref)
                if raw_ref
                else (f"INC-{fallback_num}" if fallback_num is not None else None)
            )
        elif item.related_incident_id is not None and item.related_incident_reference:
            ownership = AISourceOwnership.OTHER_INCIDENT
            owner_ref = item.related_incident_reference
        else:
            ownership = AISourceOwnership.UNKNOWN
            owner_ref = None

        citation_label = base_label
        if (
            ownership == AISourceOwnership.OTHER_INCIDENT
            and owner_ref
            and item.type in {SearchResultType.EVIDENCE, SearchResultType.TIMELINE_EVENT}
        ):
            citation_label = f"{base_label} · {owner_ref}"

        return AISource(
            _source_type(item.type),
            item.id,
            citation_label,
            item.excerpt[:700],
            item.entity_url,
            item.score,
            AISourceOrigin.SEMANTIC_RETRIEVAL,
            ownership,
            owner_ref,
        )


def _source_type(result_type: SearchResultType) -> AICitationSourceType:
    return {
        SearchResultType.INCIDENT: AICitationSourceType.INCIDENT,
        SearchResultType.SERVICE: AICitationSourceType.SERVICE,
        SearchResultType.RUNBOOK: AICitationSourceType.RUNBOOK,
        SearchResultType.EVIDENCE: AICitationSourceType.EVIDENCE,
        SearchResultType.TIMELINE_EVENT: AICitationSourceType.TIMELINE_EVENT,
    }[result_type]
