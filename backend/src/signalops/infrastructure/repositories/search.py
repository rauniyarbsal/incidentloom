from __future__ import annotations

from typing import Any, TypeVar, cast
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from signalops.domain.search import (
    RetrievalMode,
    SearchResult,
    SearchResultType,
    SemanticSearchCandidate,
)
from signalops.infrastructure.database.models import (
    EvidenceItemModel,
    IncidentModel,
    IncidentServiceModel,
    RunbookModel,
    ServiceModel,
    TimelineEventModel,
)

SearchModel = IncidentModel | ServiceModel | RunbookModel | EvidenceItemModel | TimelineEventModel
ModelT = TypeVar("ModelT", bound=SearchModel)

SEARCH_SQL = text(
    """
    WITH search_query AS (
        SELECT plainto_tsquery('simple', :query) AS value
    ), results AS (
        SELECT i.id, 'incident'::text AS type, i.title,
               left(coalesce(i.description, i.impact, ''), 500) AS excerpt,
               CASE WHEN i.title ILIKE :pattern THEN 'title'
                    WHEN coalesce(i.impact, '') ILIKE :pattern THEN 'impact'
                    ELSE 'description' END AS matched_field,
               '/incidents/' || i.id::text AS entity_url,
               i.id AS related_incident_id, NULL::uuid AS related_service_id,
               i.started_at AS occurred_at, i.updated_at,
               CASE WHEN :query = '' THEN 0.0 ELSE
                    ts_rank_cd(to_tsvector('simple', coalesce(i.title, '') || ' ' ||
                        coalesce(i.description, '') || ' ' || coalesce(i.impact, '')), sq.value)
                    + CASE WHEN i.title ILIKE :pattern THEN 0.5 ELSE 0 END END AS score
        FROM incidents i CROSS JOIN search_query sq
        WHERE i.organization_id = :organization_id
          AND (:query = '' OR to_tsvector('simple', coalesce(i.title, '') || ' ' ||
               coalesce(i.description, '') || ' ' || coalesce(i.impact, '')) @@ sq.value
               OR i.title ILIKE :pattern OR coalesce(i.description, '') ILIKE :pattern
               OR coalesce(i.impact, '') ILIKE :pattern)
          AND (CAST(:incident_id AS uuid) IS NULL OR i.id = :incident_id)
          AND (CAST(:service_id AS uuid) IS NULL OR EXISTS (SELECT 1 FROM incident_services ins
               WHERE ins.organization_id = :organization_id AND ins.incident_id = i.id
                 AND ins.service_id = :service_id))
          AND (CAST(:status AS text) IS NULL OR i.status = :status)

        UNION ALL
        SELECT s.id, 'service'::text, s.name,
               left(coalesce(s.description, ''), 500),
               CASE WHEN s.name ILIKE :pattern THEN 'name'
                    WHEN s.slug ILIKE :pattern THEN 'slug' ELSE 'description' END,
               '/services/' || s.id::text, NULL::uuid, s.id, NULL::timestamptz, s.updated_at,
               CASE WHEN :query = '' THEN 0.0 ELSE
                    ts_rank_cd(to_tsvector('simple', coalesce(s.name, '') || ' ' ||
                        coalesce(s.slug, '') || ' ' || coalesce(s.description, '')), sq.value)
                    + CASE WHEN s.name ILIKE :pattern THEN 0.5 ELSE 0 END END
        FROM services s CROSS JOIN search_query sq
        WHERE s.organization_id = :organization_id
          AND (:query = '' OR to_tsvector('simple', coalesce(s.name, '') || ' ' ||
               coalesce(s.slug, '') || ' ' || coalesce(s.description, '')) @@ sq.value
               OR s.name ILIKE :pattern OR s.slug ILIKE :pattern
               OR coalesce(s.description, '') ILIKE :pattern)
          AND (CAST(:service_id AS uuid) IS NULL OR s.id = :service_id)
          AND (CAST(:incident_id AS uuid) IS NULL OR EXISTS (SELECT 1 FROM incident_services ins
               WHERE ins.organization_id = :organization_id AND ins.incident_id = :incident_id
                 AND ins.service_id = s.id))
          AND (CAST(:status AS text) IS NULL OR s.lifecycle_status = :status)

        UNION ALL
        SELECT r.id, 'runbook'::text, r.title, left(coalesce(r.summary, r.body, ''), 500),
               CASE WHEN r.title ILIKE :pattern THEN 'title'
                    WHEN r.summary ILIKE :pattern THEN 'summary' ELSE 'body' END,
               '/runbooks/' || r.id::text, NULL::uuid, r.service_id, NULL::timestamptz,
               r.updated_at,
               CASE WHEN :query = '' THEN 0.0 ELSE
                    ts_rank_cd(to_tsvector('simple', coalesce(r.title, '') || ' ' ||
                        coalesce(r.summary, '') || ' ' || coalesce(r.body, '')), sq.value)
                    + CASE WHEN r.title ILIKE :pattern THEN 0.5 ELSE 0 END END
        FROM runbooks r CROSS JOIN search_query sq
        WHERE r.organization_id = :organization_id
          AND (:published_only = false OR r.status = 'published')
          AND (:query = '' OR to_tsvector('simple', coalesce(r.title, '') || ' ' ||
               coalesce(r.summary, '') || ' ' || coalesce(r.body, '')) @@ sq.value
               OR r.title ILIKE :pattern OR r.summary ILIKE :pattern OR r.body ILIKE :pattern)
          AND (CAST(:service_id AS uuid) IS NULL OR r.service_id = :service_id)
          AND (CAST(:incident_id AS uuid) IS NULL OR EXISTS (SELECT 1 FROM incident_services ins
               WHERE ins.organization_id = :organization_id AND ins.incident_id = :incident_id
                 AND ins.service_id = r.service_id))
          AND (CAST(:status AS text) IS NULL OR r.status = :status)

        UNION ALL
        SELECT e.id, 'evidence'::text, e.title, left(e.content, 500),
               CASE WHEN e.title ILIKE :pattern THEN 'title' ELSE 'content' END,
               '/incidents/' || e.incident_id::text || '#evidence', e.incident_id,
               e.service_id, e.occurred_at, e.updated_at,
               CASE WHEN :query = '' THEN 0.0 ELSE
                    ts_rank_cd(to_tsvector('simple', coalesce(e.title, '') || ' ' ||
                        coalesce(e.content, '')), sq.value)
                    + CASE WHEN e.title ILIKE :pattern THEN 0.5 ELSE 0 END END
        FROM evidence_items e CROSS JOIN search_query sq
        WHERE e.organization_id = :organization_id
          AND (:query = '' OR to_tsvector('simple', coalesce(e.title, '') || ' ' ||
               coalesce(e.content, '')) @@ sq.value OR e.title ILIKE :pattern
               OR e.content ILIKE :pattern)
          AND (CAST(:incident_id AS uuid) IS NULL OR e.incident_id = :incident_id)
          AND (CAST(:service_id AS uuid) IS NULL OR e.service_id = :service_id)
          AND (CAST(:status AS text) IS NULL OR EXISTS (SELECT 1 FROM incidents i
               WHERE i.organization_id = :organization_id AND i.id = e.incident_id
                 AND i.status = :status))

        UNION ALL
        SELECT t.id, 'timeline_event'::text,
               initcap(replace(t.kind, '_', ' ')), left(t.message, 500), 'message',
               '/incidents/' || t.incident_id::text || '#timeline', t.incident_id,
               NULL::uuid, t.occurred_at, NULL::timestamptz,
               CASE WHEN :query = '' THEN 0.0 ELSE
                    ts_rank_cd(to_tsvector('simple', coalesce(t.message, '')), sq.value) END
        FROM timeline_events t CROSS JOIN search_query sq
        WHERE t.organization_id = :organization_id
          AND (:query = '' OR to_tsvector('simple', coalesce(t.message, '')) @@ sq.value
               OR t.message ILIKE :pattern)
          AND (CAST(:incident_id AS uuid) IS NULL OR t.incident_id = :incident_id)
          AND (CAST(:service_id AS uuid) IS NULL OR EXISTS (SELECT 1 FROM incident_services ins
               WHERE ins.organization_id = :organization_id AND ins.incident_id = t.incident_id
                 AND ins.service_id = :service_id))
          AND (CAST(:status AS text) IS NULL OR EXISTS (SELECT 1 FROM incidents i
               WHERE i.organization_id = :organization_id AND i.id = t.incident_id
                 AND i.status = :status))
    )
    SELECT *, count(*) OVER() AS total_count
    FROM results
    WHERE (CAST(:result_type AS text) IS NULL OR type = CAST(:result_type AS text))
    ORDER BY score DESC, coalesce(occurred_at, updated_at) DESC NULLS LAST, title, id
    OFFSET :offset LIMIT :limit
    """
)


class SqlAlchemySearchRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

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
    ) -> tuple[list[SearchResult], int]:
        normalized = query or ""
        rows = (
            (
                await self._session.execute(
                    SEARCH_SQL,
                    {
                        "organization_id": organization_id,
                        "query": normalized,
                        "pattern": f"%{normalized}%",
                        "result_type": result_type.value if result_type else None,
                        "service_id": service_id,
                        "incident_id": incident_id,
                        "status": status,
                        "published_only": published_runbooks_only,
                        "offset": offset,
                        "limit": limit,
                    },
                )
            )
            .mappings()
            .all()
        )
        results = [
            SearchResult(
                id=row["id"],
                type=SearchResultType(row["type"]),
                title=row["title"],
                excerpt=row["excerpt"],
                matched_field=row["matched_field"],
                entity_url=row["entity_url"],
                related_incident_id=row["related_incident_id"],
                related_service_id=row["related_service_id"],
                occurred_at=row["occurred_at"],
                updated_at=row["updated_at"],
                score=float(row["score"] or 0),
            )
            for row in rows
        ]
        return results, int(rows[0]["total_count"]) if rows else 0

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
    ) -> tuple[list[SearchResult], int]:
        unique: list[SemanticSearchCandidate] = []
        seen: set[tuple[SearchResultType, UUID]] = set()
        for candidate in candidates:
            key = (candidate.type, candidate.entity_id)
            if key not in seen:
                seen.add(key)
                unique.append(candidate)

        ids = {
            result_type: [item.entity_id for item in unique if item.type == result_type]
            for result_type in SearchResultType
        }
        incidents = await self._load_models(
            IncidentModel, organization_id, ids[SearchResultType.INCIDENT]
        )
        services = await self._load_models(
            ServiceModel, organization_id, ids[SearchResultType.SERVICE]
        )
        runbooks = await self._load_models(
            RunbookModel, organization_id, ids[SearchResultType.RUNBOOK]
        )
        evidence = await self._load_models(
            EvidenceItemModel, organization_id, ids[SearchResultType.EVIDENCE]
        )
        timeline = await self._load_models(
            TimelineEventModel, organization_id, ids[SearchResultType.TIMELINE_EVENT]
        )

        related_incident_ids = (
            {model.id for model in incidents.values()}
            | {model.incident_id for model in evidence.values()}
            | {model.incident_id for model in timeline.values()}
        )
        if incident_id:
            related_incident_ids.add(incident_id)
        incident_context = await self._load_models(
            IncidentModel, organization_id, list(related_incident_ids)
        )
        incident_services: dict[UUID, set[UUID]] = {}
        if related_incident_ids:
            links = (
                await self._session.scalars(
                    select(IncidentServiceModel).where(
                        IncidentServiceModel.organization_id == organization_id,
                        IncidentServiceModel.incident_id.in_(related_incident_ids),
                    )
                )
            ).all()
            for link in links:
                incident_services.setdefault(link.incident_id, set()).add(link.service_id)

        hydrated: list[SearchResult] = []
        for candidate in unique:
            model: SearchModel | None
            if candidate.type == SearchResultType.INCIDENT:
                model = incidents.get(candidate.entity_id)
            elif candidate.type == SearchResultType.SERVICE:
                model = services.get(candidate.entity_id)
            elif candidate.type == SearchResultType.RUNBOOK:
                model = runbooks.get(candidate.entity_id)
            elif candidate.type == SearchResultType.EVIDENCE:
                model = evidence.get(candidate.entity_id)
            else:
                model = timeline.get(candidate.entity_id)
            if model is None or not self._matches_filters(
                model,
                service_id=service_id,
                incident_id=incident_id,
                status=status,
                published_runbooks_only=published_runbooks_only,
                incident_context=incident_context,
                incident_services=incident_services,
            ):
                continue
            hydrated.append(self._semantic_result(candidate, model, incident_context))
        return hydrated[offset : offset + limit], len(hydrated)

    async def _load_models(
        self, model_type: type[ModelT], organization_id: UUID, entity_ids: list[UUID]
    ) -> dict[UUID, ModelT]:
        if not entity_ids:
            return {}
        model = cast(Any, model_type)
        loaded = (
            await self._session.scalars(
                select(model_type).where(
                    model.organization_id == organization_id,
                    model.id.in_(entity_ids),
                )
            )
        ).all()
        return {item.id: item for item in loaded}

    @staticmethod
    def _matches_filters(
        model: SearchModel,
        *,
        service_id: UUID | None,
        incident_id: UUID | None,
        status: str | None,
        published_runbooks_only: bool,
        incident_context: dict[UUID, IncidentModel],
        incident_services: dict[UUID, set[UUID]],
    ) -> bool:
        related_incident_id: UUID | None = None
        related_service_id: UUID | None = None
        if isinstance(model, IncidentModel):
            related_incident_id = model.id
        elif isinstance(model, ServiceModel):
            related_service_id = model.id
        elif isinstance(model, RunbookModel):
            related_service_id = model.service_id
            if published_runbooks_only and model.status != "published":
                return False
        elif isinstance(model, EvidenceItemModel):
            related_incident_id = model.incident_id
            related_service_id = model.service_id
        else:
            related_incident_id = model.incident_id
        if incident_id:
            if isinstance(model, IncidentModel | EvidenceItemModel | TimelineEventModel):
                if related_incident_id != incident_id:
                    return False
            elif related_service_id not in incident_services.get(incident_id, set()):
                return False
        if service_id:
            if isinstance(model, ServiceModel | RunbookModel | EvidenceItemModel):
                if related_service_id != service_id:
                    return False
            elif not related_incident_id or service_id not in incident_services.get(
                related_incident_id, set()
            ):
                return False
        if status:
            if isinstance(model, ServiceModel):
                return model.lifecycle_status == status
            if isinstance(model, RunbookModel):
                return model.status == status
            incident = incident_context.get(related_incident_id) if related_incident_id else None
            return bool(incident and incident.status == status)
        return True

    @staticmethod
    def _semantic_result(
        candidate: SemanticSearchCandidate,
        model: SearchModel,
        incident_context: dict[UUID, IncidentModel],
    ) -> SearchResult:
        if isinstance(model, IncidentModel):
            return SearchResult(
                model.id,
                candidate.type,
                model.title,
                (model.description or model.impact or "")[:500],
                "semantic_content",
                f"/incidents/{model.id}",
                model.id,
                None,
                model.started_at,
                model.updated_at,
                candidate.score,
                RetrievalMode.SEMANTIC,
                model.id,
                f"Incident #{model.number}",
                f"INC-{model.number}",
            )
        if isinstance(model, ServiceModel):
            return SearchResult(
                model.id,
                candidate.type,
                model.name,
                (model.description or "")[:500],
                "semantic_content",
                f"/services/{model.id}",
                None,
                model.id,
                None,
                model.updated_at,
                candidate.score,
                RetrievalMode.SEMANTIC,
                model.id,
                "Service",
            )
        if isinstance(model, RunbookModel):
            return SearchResult(
                model.id,
                candidate.type,
                model.title,
                (model.summary or model.body)[:500],
                "semantic_content",
                f"/runbooks/{model.id}",
                None,
                model.service_id,
                None,
                model.updated_at,
                candidate.score,
                RetrievalMode.SEMANTIC,
                model.id,
                "Runbook",
            )
        if isinstance(model, EvidenceItemModel):
            parent = incident_context.get(model.incident_id)
            return SearchResult(
                model.id,
                candidate.type,
                model.title,
                model.content[:500],
                "semantic_content",
                f"/incidents/{model.incident_id}#evidence",
                model.incident_id,
                model.service_id,
                model.occurred_at,
                model.updated_at,
                candidate.score,
                RetrievalMode.SEMANTIC,
                model.id,
                f"Evidence · {model.source_type}",
                f"INC-{parent.number}" if parent else None,
            )
        parent = incident_context.get(model.incident_id)
        return SearchResult(
            model.id,
            candidate.type,
            model.kind.replace("_", " ").title(),
            model.message[:500],
            "semantic_content",
            f"/incidents/{model.incident_id}#timeline",
            model.incident_id,
            None,
            model.occurred_at,
            None,
            candidate.score,
            RetrievalMode.SEMANTIC,
            model.id,
            f"Timeline · {model.kind.replace('_', ' ')}",
            f"INC-{parent.number}" if parent else None,
        )
