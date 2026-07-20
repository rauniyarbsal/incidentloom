from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import ColumnElement, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from signalops.domain.incident import IncidentStatus, Severity
from signalops.domain.knowledge import (
    IncidentReference,
    KnowledgeConflictError,
    RelatedIncidentLink,
    RelationshipType,
    Runbook,
    RunbookStatus,
)
from signalops.domain.outbox import OutboxEventType
from signalops.infrastructure.database.models import (
    IncidentModel,
    IncidentRelatedLinkModel,
    RunbookModel,
    ServiceModel,
)
from signalops.infrastructure.repositories.incident import SqlAlchemyIncidentRepository
from signalops.infrastructure.repositories.outbox import enqueue_outbox


class SqlAlchemyKnowledgeRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def service_exists(self, organization_id: UUID, service_id: UUID) -> bool:
        return bool(
            await self._session.scalar(
                select(ServiceModel.id).where(
                    ServiceModel.organization_id == organization_id, ServiceModel.id == service_id
                )
            )
        )

    async def incident_exists(self, organization_id: UUID, incident_id: UUID) -> bool:
        return bool(
            await self._session.scalar(
                select(IncidentModel.id).where(
                    IncidentModel.organization_id == organization_id,
                    IncidentModel.id == incident_id,
                )
            )
        )

    async def list_runbooks(
        self,
        organization_id: UUID,
        *,
        status: RunbookStatus | None,
        service_id: UUID | None,
        query: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[Runbook], int]:
        filters: list[ColumnElement[bool]] = [RunbookModel.organization_id == organization_id]
        if status:
            filters.append(RunbookModel.status == status.value)
        if service_id:
            filters.append(RunbookModel.service_id == service_id)
        if query:
            pattern = f"%{query.strip()}%"
            filters.append(
                or_(RunbookModel.title.ilike(pattern), RunbookModel.summary.ilike(pattern))
            )
        total = await self._session.scalar(
            select(func.count()).select_from(RunbookModel).where(*filters)
        )
        models = (
            await self._session.scalars(
                select(RunbookModel)
                .options(
                    joinedload(RunbookModel.service).joinedload(ServiceModel.owning_team),
                    joinedload(RunbookModel.created_by),
                )
                .where(*filters)
                .order_by(RunbookModel.title, RunbookModel.id)
                .offset(offset)
                .limit(limit)
            )
        ).all()
        return [self._runbook(model) for model in models], int(total or 0)

    async def get_runbook(self, organization_id: UUID, runbook_id: UUID) -> Runbook | None:
        model = await self._session.scalar(
            select(RunbookModel)
            .options(
                joinedload(RunbookModel.service).joinedload(ServiceModel.owning_team),
                joinedload(RunbookModel.created_by),
            )
            .where(RunbookModel.organization_id == organization_id, RunbookModel.id == runbook_id)
        )
        return self._runbook(model) if model else None

    async def create_runbook(
        self,
        organization_id: UUID,
        *,
        service_id: UUID | None,
        title: str,
        slug: str,
        summary: str,
        body: str,
        status: RunbookStatus,
        created_by_user_id: UUID,
    ) -> Runbook:
        model = RunbookModel(
            id=uuid4(),
            organization_id=organization_id,
            service_id=service_id,
            title=title,
            slug=slug,
            summary=summary,
            body=body,
            version=1,
            status=status.value,
            created_by_user_id=created_by_user_id,
        )
        self._session.add(model)
        enqueue_outbox(
            self._session,
            organization_id=organization_id,
            aggregate_type="runbook",
            aggregate_id=model.id,
            event_type=OutboxEventType.RUNBOOK_CREATED.value,
            payload={"runbookId": str(model.id), "status": status.value},
        )
        await self._commit("A runbook with this slug already exists")
        return await self._required_runbook(organization_id, model.id)

    async def update_runbook(
        self,
        organization_id: UUID,
        runbook_id: UUID,
        expected_version: int,
        values: dict[str, object],
    ) -> Runbook | None:
        normalized = {
            key: value.value if isinstance(value, RunbookStatus) else value
            for key, value in values.items()
        }
        result = await self._session.execute(
            update(RunbookModel)
            .where(
                RunbookModel.organization_id == organization_id,
                RunbookModel.id == runbook_id,
                RunbookModel.version == expected_version,
            )
            .values(**normalized, version=RunbookModel.version + 1)
        )
        if result.rowcount == 0:
            await self._session.rollback()
            return None
        enqueue_outbox(
            self._session,
            organization_id=organization_id,
            aggregate_type="runbook",
            aggregate_id=runbook_id,
            event_type=OutboxEventType.RUNBOOK_UPDATED.value,
            payload={
                "runbookId": str(runbook_id),
                "version": expected_version + 1,
                "changedFields": sorted(values),
            },
        )
        await self._commit("The runbook slug or version conflicts")
        return await self._required_runbook(organization_id, runbook_id)

    async def list_related(
        self, organization_id: UUID, source_incident_id: UUID
    ) -> list[RelatedIncidentLink]:
        models = (
            await self._session.scalars(
                select(IncidentRelatedLinkModel)
                .options(
                    joinedload(IncidentRelatedLinkModel.related_incident),
                    joinedload(IncidentRelatedLinkModel.created_by),
                )
                .where(
                    IncidentRelatedLinkModel.organization_id == organization_id,
                    IncidentRelatedLinkModel.source_incident_id == source_incident_id,
                )
                .order_by(IncidentRelatedLinkModel.created_at, IncidentRelatedLinkModel.id)
            )
        ).all()
        return [self._related(model) for model in models]

    async def create_related(
        self,
        organization_id: UUID,
        source_incident_id: UUID,
        *,
        related_incident_id: UUID,
        relationship_type: RelationshipType,
        note: str | None,
        created_by_user_id: UUID,
    ) -> RelatedIncidentLink:
        model = IncidentRelatedLinkModel(
            id=uuid4(),
            organization_id=organization_id,
            source_incident_id=source_incident_id,
            related_incident_id=related_incident_id,
            relationship_type=relationship_type.value,
            note=note,
            created_by_user_id=created_by_user_id,
        )
        self._session.add(model)
        enqueue_outbox(
            self._session,
            organization_id=organization_id,
            aggregate_type="related_incident",
            aggregate_id=model.id,
            event_type=OutboxEventType.RELATED_INCIDENT_CREATED.value,
            payload={
                "sourceIncidentId": str(source_incident_id),
                "relatedIncidentId": str(related_incident_id),
                "relationshipType": relationship_type.value,
            },
        )
        await self._commit("This related-incident link already exists")
        return await self._required_related(organization_id, model.id)

    @staticmethod
    def _runbook(model: RunbookModel) -> Runbook:
        service = SqlAlchemyIncidentRepository._service(model.service) if model.service else None
        return Runbook(
            model.id,
            model.organization_id,
            service,
            model.title,
            model.slug,
            model.summary,
            model.body,
            model.version,
            RunbookStatus(model.status),
            model.created_by_user_id,
            model.created_by.display_name,
            model.created_at,
            model.updated_at,
        )

    @staticmethod
    def _related(model: IncidentRelatedLinkModel) -> RelatedIncidentLink:
        incident = model.related_incident
        reference = IncidentReference(
            incident.id,
            incident.number,
            incident.title,
            Severity(incident.severity),
            IncidentStatus(incident.status),
            incident.impact,
        )
        return RelatedIncidentLink(
            model.id,
            model.organization_id,
            model.source_incident_id,
            reference,
            RelationshipType(model.relationship_type),
            model.note,
            model.created_by_user_id,
            model.created_by.display_name,
            model.created_at,
        )

    async def _required_runbook(self, organization_id: UUID, runbook_id: UUID) -> Runbook:
        runbook = await self.get_runbook(organization_id, runbook_id)
        if not runbook:
            raise RuntimeError("Committed runbook could not be reloaded")
        return runbook

    async def _required_related(self, organization_id: UUID, link_id: UUID) -> RelatedIncidentLink:
        model = await self._session.scalar(
            select(IncidentRelatedLinkModel)
            .options(
                joinedload(IncidentRelatedLinkModel.related_incident),
                joinedload(IncidentRelatedLinkModel.created_by),
            )
            .where(
                IncidentRelatedLinkModel.organization_id == organization_id,
                IncidentRelatedLinkModel.id == link_id,
            )
        )
        if not model:
            raise RuntimeError("Committed related link could not be reloaded")
        return self._related(model)

    async def _commit(self, detail: str) -> None:
        try:
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            raise KnowledgeConflictError(detail) from exc
