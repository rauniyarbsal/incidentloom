from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from signalops.domain.ai import (
    AIBriefingContext,
    AICitation,
    AICitationSourceType,
    AIConflictError,
    AIGeneration,
    AIGenerationKind,
    AIGenerationStatus,
    AIProviderResult,
    AISource,
    AISourceOrigin,
    AISourceOwnership,
    IncidentArtifact,
)
from signalops.domain.identity import Role
from signalops.domain.outbox import OutboxEventType
from signalops.infrastructure.database.models import (
    AICitationModel,
    AIGenerationModel,
    EvidenceItemModel,
    IncidentArtifactModel,
    IncidentModel,
    IncidentRelatedLinkModel,
    IncidentServiceModel,
    MembershipModel,
    RunbookModel,
    ServiceModel,
    TimelineEventModel,
    UserModel,
)
from signalops.infrastructure.repositories.outbox import enqueue_outbox


class SqlAlchemyAIRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def incident_exists(self, organization_id: UUID, incident_id: UUID) -> bool:
        return bool(
            await self._session.scalar(
                select(IncidentModel.id).where(
                    IncidentModel.organization_id == organization_id,
                    IncidentModel.id == incident_id,
                )
            )
        )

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
        generation = AIGenerationModel(
            id=uuid4(),
            organization_id=organization_id,
            incident_id=incident_id,
            requested_by_user_id=requested_by_user_id,
            kind=AIGenerationKind.INCIDENT_BRIEFING.value,
            status=AIGenerationStatus.QUEUED.value,
            prompt_version=prompt_version,
            provider=provider,
            model=model,
            warnings=[],
        )
        self._session.add(generation)
        enqueue_outbox(
            self._session,
            organization_id=organization_id,
            aggregate_type="ai_generation",
            aggregate_id=generation.id,
            event_type=OutboxEventType.AI_BRIEFING_REQUESTED.value,
            payload={"incidentId": str(incident_id)},
        )
        try:
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            if "uq_ai_generations_active_incident" in str(exc):
                raise AIConflictError(
                    "An investigation briefing generation is already queued or running "
                    "for this incident"
                ) from exc
            raise
        return self._generation(generation)

    async def get_generation(
        self, organization_id: UUID, generation_id: UUID
    ) -> AIGeneration | None:
        model = await self._session.scalar(
            select(AIGenerationModel).where(
                AIGenerationModel.organization_id == organization_id,
                AIGenerationModel.id == generation_id,
            )
        )
        return self._generation(model) if model else None

    async def mark_running(self, organization_id: UUID, generation_id: UUID) -> AIGeneration | None:
        now = datetime.now(UTC)
        result = await self._session.execute(
            update(AIGenerationModel)
            .where(
                AIGenerationModel.organization_id == organization_id,
                AIGenerationModel.id == generation_id,
                AIGenerationModel.status == AIGenerationStatus.QUEUED.value,
            )
            .values(status=AIGenerationStatus.RUNNING.value, started_at=now, error_message=None)
        )
        await self._session.commit()
        return (
            await self.get_generation(organization_id, generation_id) if result.rowcount else None
        )

    async def recover_stale_running(
        self, organization_id: UUID, generation_id: UUID, stale_before: datetime, error: str
    ) -> AIGeneration | None:
        now = datetime.now(UTC)
        result = await self._session.execute(
            update(AIGenerationModel)
            .where(
                AIGenerationModel.organization_id == organization_id,
                AIGenerationModel.id == generation_id,
                AIGenerationModel.status == AIGenerationStatus.RUNNING.value,
                AIGenerationModel.started_at <= stale_before,
            )
            .values(
                status=AIGenerationStatus.FAILED.value,
                error_message=error[:4000],
                completed_at=now,
            )
        )
        await self._session.commit()
        return (
            await self.get_generation(organization_id, generation_id) if result.rowcount else None
        )

    async def load_context(
        self, organization_id: UUID, generation_id: UUID
    ) -> AIBriefingContext | None:
        generation = await self._session.scalar(
            select(AIGenerationModel).where(
                AIGenerationModel.organization_id == organization_id,
                AIGenerationModel.id == generation_id,
            )
        )
        if not generation:
            return None
        incident = await self._session.scalar(
            select(IncidentModel).where(
                IncidentModel.organization_id == organization_id,
                IncidentModel.id == generation.incident_id,
            )
        )
        if not incident:
            return None
        membership_role = await self._session.scalar(
            select(MembershipModel.role).where(
                MembershipModel.organization_id == organization_id,
                MembershipModel.user_id == generation.requested_by_user_id,
            )
        )
        links = (
            await self._session.scalars(
                select(IncidentServiceModel).where(
                    IncidentServiceModel.organization_id == organization_id,
                    IncidentServiceModel.incident_id == incident.id,
                )
            )
        ).all()
        service_ids = [link.service_id for link in links]
        services = (
            (
                await self._session.scalars(
                    select(ServiceModel).where(
                        ServiceModel.organization_id == organization_id,
                        ServiceModel.id.in_(service_ids),
                    )
                )
            ).all()
            if service_ids
            else []
        )
        timeline = list(
            (
                await self._session.scalars(
                    select(TimelineEventModel)
                    .where(
                        TimelineEventModel.organization_id == organization_id,
                        TimelineEventModel.incident_id == incident.id,
                    )
                    .order_by(TimelineEventModel.occurred_at.desc())
                    .limit(50)
                )
            ).all()
        )
        timeline.reverse()
        evidence = (
            await self._session.scalars(
                select(EvidenceItemModel)
                .where(
                    EvidenceItemModel.organization_id == organization_id,
                    EvidenceItemModel.incident_id == incident.id,
                )
                .order_by(EvidenceItemModel.created_at.desc())
                .limit(30)
            )
        ).all()
        runbook_query = (
            select(RunbookModel)
            .where(
                RunbookModel.organization_id == organization_id,
                RunbookModel.service_id.in_(service_ids),
            )
            .order_by(RunbookModel.updated_at.desc())
            .limit(10)
        )
        if membership_role != Role.ADMIN.value:
            runbook_query = runbook_query.where(RunbookModel.status == "published")
        runbooks = (await self._session.scalars(runbook_query)).all() if service_ids else []
        related_links = (
            await self._session.scalars(
                select(IncidentRelatedLinkModel)
                .where(
                    IncidentRelatedLinkModel.organization_id == organization_id,
                    IncidentRelatedLinkModel.source_incident_id == incident.id,
                )
                .order_by(IncidentRelatedLinkModel.created_at.desc())
                .limit(10)
            )
        ).all()
        related_ids = [link.related_incident_id for link in related_links]
        related = (
            (
                await self._session.scalars(
                    select(IncidentModel).where(
                        IncidentModel.organization_id == organization_id,
                        IncidentModel.id.in_(related_ids),
                    )
                )
            ).all()
            if related_ids
            else []
        )
        target_ref = f"INC-{incident.number}"
        sources = [
            AISource(
                AICitationSourceType.INCIDENT,
                incident.id,
                target_ref,
                " ".join(
                    value
                    for value in [incident.title, incident.description, incident.impact]
                    if value
                )[:700],
                f"/incidents/{incident.id}",
                1.0,
                AISourceOrigin.DIRECT_CONTEXT,
                AISourceOwnership.TARGET_INCIDENT,
                target_ref,
            )
        ]
        sources.extend(
            AISource(
                AICitationSourceType.SERVICE,
                item.id,
                item.name,
                (item.description or item.name)[:700],
                f"/services/{item.id}",
                None,
                AISourceOrigin.DIRECT_CONTEXT,
                AISourceOwnership.SHARED_KNOWLEDGE,
            )
            for item in services
        )
        sources.extend(
            AISource(
                AICitationSourceType.TIMELINE_EVENT,
                item.id,
                f"Timeline · {item.kind.replace('_', ' ')}",
                item.message[:700],
                f"/incidents/{incident.id}#timeline",
                None,
                AISourceOrigin.DIRECT_CONTEXT,
                AISourceOwnership.TARGET_INCIDENT,
                target_ref,
            )
            for item in timeline
        )
        sources.extend(
            AISource(
                AICitationSourceType.EVIDENCE,
                item.id,
                f"Evidence · {item.title}",
                item.content[:700],
                f"/incidents/{incident.id}#evidence",
                None,
                AISourceOrigin.DIRECT_CONTEXT,
                AISourceOwnership.TARGET_INCIDENT,
                target_ref,
            )
            for item in evidence
        )
        sources.extend(
            AISource(
                AICitationSourceType.RUNBOOK,
                item.id,
                f"Runbook · {item.title}",
                f"{item.summary}\n{item.body}"[:700],
                f"/runbooks/{item.id}",
                None,
                AISourceOrigin.DIRECT_CONTEXT,
                AISourceOwnership.SHARED_KNOWLEDGE,
            )
            for item in runbooks
        )
        sources.extend(
            AISource(
                AICitationSourceType.RELATED_INCIDENT,
                item.id,
                f"Related incident · INC-{item.number}",
                " ".join(value for value in [item.title, item.description, item.impact] if value)[
                    :700
                ],
                f"/incidents/{item.id}",
                None,
                AISourceOrigin.DIRECT_CONTEXT,
                AISourceOwnership.RELATED_INCIDENT,
                f"INC-{item.number}",
            )
            for item in related
        )
        return AIBriefingContext(
            incident.id,
            {
                "reference": target_ref,
                "number": incident.number,
                "title": incident.title,
                "description": incident.description,
                "impact": incident.impact,
                "severity": incident.severity,
                "status": incident.status,
                "startedAt": incident.started_at.isoformat(),
            },
            sources,
            {
                "timelineCount": len(timeline),
                "evidenceCount": len(evidence),
                "runbookCount": len(runbooks),
                "relatedIncidentCount": len(related),
                "serviceCount": len(services),
                "requesterRole": membership_role or "responder",
            },
        )

    async def complete_generation(
        self,
        organization_id: UUID,
        generation_id: UUID,
        result: AIProviderResult,
        citations: list[AISource],
        latency_ms: int,
    ) -> AIGeneration | None:
        now = datetime.now(UTC)
        updated = await self._session.execute(
            update(AIGenerationModel)
            .where(
                AIGenerationModel.organization_id == organization_id,
                AIGenerationModel.id == generation_id,
                AIGenerationModel.status == AIGenerationStatus.RUNNING.value,
            )
            .values(
                status=AIGenerationStatus.COMPLETED.value,
                draft_content=result.content,
                warnings=result.warnings,
                input_token_count=result.input_token_count,
                output_token_count=result.output_token_count,
                latency_ms=latency_ms,
                completed_at=now,
                error_message=None,
            )
        )
        if not updated.rowcount:
            await self._session.rollback()
            return None
        for source in citations:
            self._session.add(
                AICitationModel(
                    id=uuid4(),
                    organization_id=organization_id,
                    generation_id=generation_id,
                    source_type=source.source_type.value,
                    source_id=source.source_id,
                    citation_label=source.citation_label,
                    excerpt=source.excerpt,
                    relevance_score=source.relevance_score,
                )
            )
        await self._session.commit()
        return await self.get_generation(organization_id, generation_id)

    async def fail_generation(
        self, organization_id: UUID, generation_id: UUID, error: str
    ) -> AIGeneration | None:
        await self._session.execute(
            update(AIGenerationModel)
            .where(
                AIGenerationModel.organization_id == organization_id,
                AIGenerationModel.id == generation_id,
                AIGenerationModel.status == AIGenerationStatus.RUNNING.value,
            )
            .values(
                status=AIGenerationStatus.FAILED.value,
                error_message=error[:4000],
                completed_at=datetime.now(UTC),
            )
        )
        await self._session.commit()
        return await self.get_generation(organization_id, generation_id)

    async def cancel_generation(
        self, organization_id: UUID, generation_id: UUID
    ) -> AIGeneration | None:
        result = await self._session.execute(
            update(AIGenerationModel)
            .where(
                AIGenerationModel.organization_id == organization_id,
                AIGenerationModel.id == generation_id,
                AIGenerationModel.status.in_(
                    [AIGenerationStatus.QUEUED.value, AIGenerationStatus.RUNNING.value]
                ),
            )
            .values(status=AIGenerationStatus.CANCELLED.value, completed_at=datetime.now(UTC))
        )
        await self._session.commit()
        return (
            await self.get_generation(organization_id, generation_id) if result.rowcount else None
        )

    async def accept_generation(
        self, organization_id: UUID, generation_id: UUID, accepted_by_user_id: UUID
    ) -> IncidentArtifact | None:
        generation = await self._session.scalar(
            select(AIGenerationModel).where(
                AIGenerationModel.organization_id == organization_id,
                AIGenerationModel.id == generation_id,
                AIGenerationModel.status == AIGenerationStatus.COMPLETED.value,
            )
        )
        if not generation or not generation.draft_content:
            return None
        existing = await self._session.scalar(
            select(IncidentArtifactModel).where(
                IncidentArtifactModel.organization_id == organization_id,
                IncidentArtifactModel.accepted_generation_id == generation_id,
            )
        )
        if existing:
            return None
        citation_models = (
            await self._session.scalars(
                select(AICitationModel).where(
                    AICitationModel.organization_id == organization_id,
                    AICitationModel.generation_id == generation_id,
                )
            )
        ).all()
        content = dict(generation.draft_content)
        content["citations"] = [
            {
                "sourceType": item.source_type,
                "sourceId": str(item.source_id),
                "citationLabel": item.citation_label,
                "excerpt": item.excerpt,
            }
            for item in citation_models
        ]
        previous_version = await self._session.scalar(
            select(func.max(IncidentArtifactModel.version)).where(
                IncidentArtifactModel.organization_id == organization_id,
                IncidentArtifactModel.incident_id == generation.incident_id,
            )
        )
        artifact = IncidentArtifactModel(
            id=uuid4(),
            organization_id=organization_id,
            incident_id=generation.incident_id,
            artifact_type="ai_briefing",
            title="Accepted AI investigation briefing",
            content=content,
            accepted_generation_id=generation_id,
            accepted_by_user_id=accepted_by_user_id,
            version=int(previous_version or 0) + 1,
        )
        self._session.add(artifact)
        await self._session.commit()
        await self._session.refresh(artifact)
        accepted_by = await self._session.scalar(
            select(UserModel.display_name).where(UserModel.id == accepted_by_user_id)
        )
        return self._artifact(artifact, accepted_by)

    async def list_artifacts(
        self, organization_id: UUID, incident_id: UUID
    ) -> list[IncidentArtifact]:
        rows = (
            await self._session.execute(
                select(IncidentArtifactModel, UserModel.display_name)
                .join(UserModel, UserModel.id == IncidentArtifactModel.accepted_by_user_id)
                .where(
                    IncidentArtifactModel.organization_id == organization_id,
                    IncidentArtifactModel.incident_id == incident_id,
                )
                .order_by(IncidentArtifactModel.created_at.desc())
            )
        ).all()
        return [self._artifact(model, display_name) for model, display_name in rows]

    async def list_valid_citations(
        self,
        organization_id: UUID,
        generation_id: UUID,
        *,
        published_runbooks_only: bool,
    ) -> list[AICitation]:
        models = (
            await self._session.scalars(
                select(AICitationModel)
                .where(
                    AICitationModel.organization_id == organization_id,
                    AICitationModel.generation_id == generation_id,
                )
                .order_by(AICitationModel.created_at, AICitationModel.id)
            )
        ).all()
        valid: list[AICitation] = []
        for model in models:
            url = await self._source_url(
                organization_id,
                AICitationSourceType(model.source_type),
                model.source_id,
                published_runbooks_only=published_runbooks_only,
            )
            if url:
                valid.append(
                    AICitation(
                        model.id,
                        AICitationSourceType(model.source_type),
                        model.source_id,
                        model.citation_label,
                        model.excerpt,
                        model.relevance_score,
                        url,
                        model.created_at,
                    )
                )
        return valid

    async def _source_url(
        self,
        organization_id: UUID,
        source_type: AICitationSourceType,
        source_id: UUID,
        *,
        published_runbooks_only: bool,
    ) -> str | None:
        model_type: Any = {
            AICitationSourceType.INCIDENT: IncidentModel,
            AICitationSourceType.RELATED_INCIDENT: IncidentModel,
            AICitationSourceType.SERVICE: ServiceModel,
            AICitationSourceType.RUNBOOK: RunbookModel,
            AICitationSourceType.EVIDENCE: EvidenceItemModel,
            AICitationSourceType.TIMELINE_EVENT: TimelineEventModel,
        }[source_type]
        query = select(model_type).where(
            model_type.organization_id == organization_id, model_type.id == source_id
        )
        if source_type == AICitationSourceType.RUNBOOK and published_runbooks_only:
            query = query.where(RunbookModel.status == "published")
        model = await self._session.scalar(query)
        if not model:
            return None
        if source_type == AICitationSourceType.SERVICE:
            return f"/services/{source_id}"
        if source_type == AICitationSourceType.RUNBOOK:
            return f"/runbooks/{source_id}"
        incident_id = (
            source_id
            if source_type in {AICitationSourceType.INCIDENT, AICitationSourceType.RELATED_INCIDENT}
            else model.incident_id
        )
        anchor = (
            "#evidence"
            if source_type == AICitationSourceType.EVIDENCE
            else "#timeline"
            if source_type == AICitationSourceType.TIMELINE_EVENT
            else ""
        )
        return f"/incidents/{incident_id}{anchor}"

    @staticmethod
    def _generation(model: AIGenerationModel) -> AIGeneration:
        return AIGeneration(
            model.id,
            model.organization_id,
            model.incident_id,
            model.requested_by_user_id,
            AIGenerationKind(model.kind),
            AIGenerationStatus(model.status),
            model.prompt_version,
            model.provider,
            model.model,
            model.input_token_count,
            model.output_token_count,
            model.latency_ms,
            dict(model.draft_content) if model.draft_content else None,
            [str(item) for item in model.warnings],
            model.error_message,
            [],
            model.created_at,
            model.started_at,
            model.completed_at,
        )

    @staticmethod
    def _artifact(
        model: IncidentArtifactModel, accepted_by_display_name: str | None = None
    ) -> IncidentArtifact:
        return IncidentArtifact(
            model.id,
            model.incident_id,
            model.artifact_type,
            model.title,
            dict(model.content),
            model.accepted_generation_id,
            model.accepted_by_user_id,
            model.created_at,
            model.updated_at,
            model.version,
            accepted_by_display_name,
        )
