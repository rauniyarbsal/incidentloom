from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import ColumnElement, case, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from signalops.domain.outbox import OutboxEventType
from signalops.domain.semantic import (
    SemanticDocument,
    SemanticEntityType,
    SemanticIndexRecord,
    SemanticIndexStatus,
    SemanticIndexSummary,
)
from signalops.infrastructure.database.models import (
    EvidenceItemModel,
    IncidentModel,
    RunbookModel,
    SemanticIndexRecordModel,
    ServiceModel,
    TimelineEventModel,
)
from signalops.infrastructure.repositories.outbox import enqueue_outbox


class SqlAlchemySemanticRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def load_document(
        self, organization_id: UUID, entity_type: SemanticEntityType, entity_id: UUID
    ) -> SemanticDocument | None:
        if entity_type == SemanticEntityType.RUNBOOK:
            runbook = await self._session.scalar(
                select(RunbookModel).where(
                    RunbookModel.organization_id == organization_id,
                    RunbookModel.id == entity_id,
                )
            )
            return (
                SemanticDocument(
                    organization_id,
                    entity_type,
                    runbook.id,
                    f"{runbook.title}\n{runbook.summary}\n{runbook.body}",
                    runbook.service_id,
                    None,
                    {
                        "status": runbook.status,
                        "slug": runbook.slug,
                        "version": runbook.version,
                    },
                )
                if runbook
                else None
            )
        if entity_type == SemanticEntityType.EVIDENCE:
            evidence = await self._session.scalar(
                select(EvidenceItemModel).where(
                    EvidenceItemModel.organization_id == organization_id,
                    EvidenceItemModel.id == entity_id,
                )
            )
            return (
                SemanticDocument(
                    organization_id,
                    entity_type,
                    evidence.id,
                    f"{evidence.title}\n{evidence.content}",
                    evidence.service_id,
                    evidence.incident_id,
                    {"sourceType": evidence.source_type},
                )
                if evidence
                else None
            )
        if entity_type == SemanticEntityType.TIMELINE:
            timeline = await self._session.scalar(
                select(TimelineEventModel).where(
                    TimelineEventModel.organization_id == organization_id,
                    TimelineEventModel.id == entity_id,
                )
            )
            return (
                SemanticDocument(
                    organization_id,
                    entity_type,
                    timeline.id,
                    f"{timeline.kind}\n{timeline.message}",
                    None,
                    timeline.incident_id,
                    {
                        "kind": timeline.kind,
                        "occurredAt": timeline.occurred_at.isoformat(),
                    },
                )
                if timeline
                else None
            )
        if entity_type == SemanticEntityType.INCIDENT:
            incident = await self._session.scalar(
                select(IncidentModel).where(
                    IncidentModel.organization_id == organization_id,
                    IncidentModel.id == entity_id,
                )
            )
            return (
                SemanticDocument(
                    organization_id,
                    entity_type,
                    incident.id,
                    "\n".join(
                        value
                        for value in [incident.title, incident.description, incident.impact]
                        if value
                    ),
                    None,
                    incident.id,
                    {
                        "number": incident.number,
                        "severity": incident.severity,
                        "status": incident.status,
                    },
                )
                if incident
                else None
            )
        service = await self._session.scalar(
            select(ServiceModel).where(
                ServiceModel.organization_id == organization_id,
                ServiceModel.id == entity_id,
            )
        )
        return (
            SemanticDocument(
                organization_id,
                entity_type,
                service.id,
                "\n".join(value for value in [service.name, service.description] if value),
                service.id,
                None,
                {
                    "slug": service.slug,
                    "tier": service.tier,
                    "lifecycleStatus": service.lifecycle_status,
                    "version": service.version,
                },
            )
            if service
            else None
        )

    async def list_entity_ids(self, entity_type: SemanticEntityType) -> list[tuple[UUID, UUID]]:
        if entity_type == SemanticEntityType.RUNBOOK:
            statement = select(RunbookModel.organization_id, RunbookModel.id)
        elif entity_type == SemanticEntityType.EVIDENCE:
            statement = select(EvidenceItemModel.organization_id, EvidenceItemModel.id)
        elif entity_type == SemanticEntityType.TIMELINE:
            statement = select(TimelineEventModel.organization_id, TimelineEventModel.id)
        elif entity_type == SemanticEntityType.INCIDENT:
            statement = select(IncidentModel.organization_id, IncidentModel.id)
        else:
            statement = select(ServiceModel.organization_id, ServiceModel.id)
        rows = (await self._session.execute(statement)).all()
        return [(row.organization_id, row.id) for row in rows]

    @staticmethod
    def _record(model: SemanticIndexRecordModel) -> SemanticIndexRecord:
        return SemanticIndexRecord(
            model.id,
            model.organization_id,
            SemanticEntityType(model.entity_type),
            model.entity_id,
            SemanticIndexStatus(model.status),
            model.content_hash,
            model.embedding_version,
            model.indexed_points,
            model.last_indexed_at,
            model.last_error,
            model.created_at,
            model.updated_at,
        )

    async def get_record(
        self, organization_id: UUID, entity_type: SemanticEntityType, entity_id: UUID
    ) -> SemanticIndexRecord | None:
        model = await self._session.scalar(
            select(SemanticIndexRecordModel).where(
                SemanticIndexRecordModel.organization_id == organization_id,
                SemanticIndexRecordModel.entity_type == entity_type.value,
                SemanticIndexRecordModel.entity_id == entity_id,
            )
        )
        return self._record(model) if model else None

    async def mark_indexing(
        self,
        document: SemanticDocument,
        content_hash: str,
        embedding_version: str,
    ) -> SemanticIndexRecord:
        now = datetime.now(UTC)
        statement = (
            insert(SemanticIndexRecordModel)
            .values(
                id=uuid4(),
                organization_id=document.organization_id,
                entity_type=document.entity_type.value,
                entity_id=document.entity_id,
                status=SemanticIndexStatus.INDEXING.value,
                content_hash=content_hash,
                embedding_version=embedding_version,
                indexed_points=0,
                last_error=None,
                updated_at=now,
            )
            .on_conflict_do_update(
                constraint="uq_semantic_record_entity",
                set_={
                    "status": SemanticIndexStatus.INDEXING.value,
                    "content_hash": content_hash,
                    "embedding_version": embedding_version,
                    "last_error": None,
                    "updated_at": now,
                },
            )
        )
        await self._session.execute(statement)
        await self._session.commit()
        record = await self.get_record(
            document.organization_id, document.entity_type, document.entity_id
        )
        if record is None:
            raise RuntimeError("Semantic index record could not be loaded")
        return record

    async def mark_indexed(
        self,
        organization_id: UUID,
        entity_type: SemanticEntityType,
        entity_id: UUID,
        indexed_points: int,
    ) -> SemanticIndexRecord:
        return await self._update_status(
            organization_id,
            entity_type,
            entity_id,
            status=SemanticIndexStatus.INDEXED,
            indexed_points=indexed_points,
            last_error=None,
            last_indexed_at=datetime.now(UTC),
        )

    async def mark_failed(
        self,
        organization_id: UUID,
        entity_type: SemanticEntityType,
        entity_id: UUID,
        error: str,
    ) -> SemanticIndexRecord:
        return await self._update_status(
            organization_id,
            entity_type,
            entity_id,
            status=SemanticIndexStatus.FAILED,
            last_error=error[:4000],
        )

    async def _update_status(
        self,
        organization_id: UUID,
        entity_type: SemanticEntityType,
        entity_id: UUID,
        **values: object,
    ) -> SemanticIndexRecord:
        await self._session.execute(
            update(SemanticIndexRecordModel)
            .where(
                SemanticIndexRecordModel.organization_id == organization_id,
                SemanticIndexRecordModel.entity_type == entity_type.value,
                SemanticIndexRecordModel.entity_id == entity_id,
            )
            .values(**values, updated_at=datetime.now(UTC))
        )
        await self._session.commit()
        record = await self.get_record(organization_id, entity_type, entity_id)
        if record is None:
            raise RuntimeError("Semantic index record could not be updated")
        return record

    async def list_records(
        self,
        organization_id: UUID,
        *,
        status: SemanticIndexStatus | None,
        entity_type: SemanticEntityType | None,
        offset: int,
        limit: int,
    ) -> tuple[list[SemanticIndexRecord], int]:
        filters: list[ColumnElement[bool]] = [
            SemanticIndexRecordModel.organization_id == organization_id
        ]
        if status:
            filters.append(SemanticIndexRecordModel.status == status.value)
        if entity_type:
            filters.append(SemanticIndexRecordModel.entity_type == entity_type.value)
        total = await self._session.scalar(
            select(func.count()).select_from(SemanticIndexRecordModel).where(*filters)
        )
        models = (
            await self._session.scalars(
                select(SemanticIndexRecordModel)
                .where(*filters)
                .order_by(SemanticIndexRecordModel.updated_at.desc(), SemanticIndexRecordModel.id)
                .offset(offset)
                .limit(limit)
            )
        ).all()
        return [self._record(model) for model in models], int(total or 0)

    async def summaries(self, organization_id: UUID) -> list[SemanticIndexSummary]:
        rows = (
            await self._session.execute(
                select(
                    SemanticIndexRecordModel.entity_type,
                    func.count().label("total"),
                    func.sum(
                        case((SemanticIndexRecordModel.status == "indexed", 1), else_=0)
                    ).label("indexed"),
                    func.sum(
                        case(
                            (SemanticIndexRecordModel.status.in_(["pending", "indexing"]), 1),
                            else_=0,
                        )
                    ).label("pending"),
                    func.sum(case((SemanticIndexRecordModel.status == "failed", 1), else_=0)).label(
                        "failed"
                    ),
                )
                .where(SemanticIndexRecordModel.organization_id == organization_id)
                .group_by(SemanticIndexRecordModel.entity_type)
            )
        ).all()
        values = {row.entity_type: row for row in rows}
        return [
            SemanticIndexSummary(
                entity_type,
                int(values[entity_type.value].total) if entity_type.value in values else 0,
                int(values[entity_type.value].indexed) if entity_type.value in values else 0,
                int(values[entity_type.value].pending) if entity_type.value in values else 0,
                int(values[entity_type.value].failed) if entity_type.value in values else 0,
            )
            for entity_type in SemanticEntityType
        ]

    async def request_retry(
        self, organization_id: UUID, entity_type: SemanticEntityType, entity_id: UUID
    ) -> SemanticIndexRecord | None:
        result = await self._session.execute(
            update(SemanticIndexRecordModel)
            .where(
                SemanticIndexRecordModel.organization_id == organization_id,
                SemanticIndexRecordModel.entity_type == entity_type.value,
                SemanticIndexRecordModel.entity_id == entity_id,
                SemanticIndexRecordModel.status == SemanticIndexStatus.FAILED.value,
            )
            .values(
                status=SemanticIndexStatus.PENDING.value,
                last_error=None,
                updated_at=datetime.now(UTC),
            )
        )
        if result.rowcount == 0:
            await self._session.rollback()
            return None
        enqueue_outbox(
            self._session,
            organization_id=organization_id,
            aggregate_type=entity_type.value,
            aggregate_id=entity_id,
            event_type=_event_type(entity_type),
            payload={"semanticReindex": True},
        )
        await self._session.commit()
        return await self.get_record(organization_id, entity_type, entity_id)

    async def queue_reindex(
        self,
        organization_id: UUID,
        entity_type: SemanticEntityType,
        entity_id: UUID,
        embedding_version: str,
    ) -> None:
        now = datetime.now(UTC)
        await self._session.execute(
            insert(SemanticIndexRecordModel)
            .values(
                id=uuid4(),
                organization_id=organization_id,
                entity_type=entity_type.value,
                entity_id=entity_id,
                status=SemanticIndexStatus.PENDING.value,
                embedding_version=embedding_version,
                indexed_points=0,
                updated_at=now,
            )
            .on_conflict_do_update(
                constraint="uq_semantic_record_entity",
                set_={
                    "status": SemanticIndexStatus.PENDING.value,
                    "content_hash": None,
                    "embedding_version": embedding_version,
                    "last_error": None,
                    "updated_at": now,
                },
            )
        )
        enqueue_outbox(
            self._session,
            organization_id=organization_id,
            aggregate_type=entity_type.value,
            aggregate_id=entity_id,
            event_type=_event_type(entity_type),
            payload={"semanticReindex": True},
        )


def _event_type(entity_type: SemanticEntityType) -> str:
    return {
        SemanticEntityType.RUNBOOK: OutboxEventType.RUNBOOK_UPDATED.value,
        SemanticEntityType.EVIDENCE: OutboxEventType.EVIDENCE_CREATED.value,
        SemanticEntityType.TIMELINE: OutboxEventType.TIMELINE_EVENT_CREATED.value,
        SemanticEntityType.INCIDENT: OutboxEventType.INCIDENT_UPDATED.value,
        SemanticEntityType.SERVICE: OutboxEventType.SERVICE_UPDATED.value,
    }[entity_type]
