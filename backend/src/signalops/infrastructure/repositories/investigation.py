from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from signalops.domain.incident import IncidentConflictError
from signalops.domain.investigation import (
    EvidenceItem,
    EvidenceSourceType,
    TimelineEvent,
    TimelineEventKind,
)
from signalops.domain.outbox import OutboxEventType
from signalops.infrastructure.database.models import (
    EvidenceItemModel,
    IncidentModel,
    ServiceModel,
    TimelineEventModel,
)
from signalops.infrastructure.repositories.incident import SqlAlchemyIncidentRepository
from signalops.infrastructure.repositories.outbox import enqueue_outbox


class SqlAlchemyInvestigationRepository:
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

    async def service_exists(self, organization_id: UUID, service_id: UUID) -> bool:
        return bool(
            await self._session.scalar(
                select(ServiceModel.id).where(
                    ServiceModel.organization_id == organization_id, ServiceModel.id == service_id
                )
            )
        )

    async def list_timeline(self, organization_id: UUID, incident_id: UUID) -> list[TimelineEvent]:
        models = (
            await self._session.scalars(
                select(TimelineEventModel)
                .options(joinedload(TimelineEventModel.actor))
                .where(
                    TimelineEventModel.organization_id == organization_id,
                    TimelineEventModel.incident_id == incident_id,
                )
                .order_by(
                    TimelineEventModel.occurred_at,
                    TimelineEventModel.created_at,
                    TimelineEventModel.id,
                )
            )
        ).all()
        return [self._timeline(model) for model in models]

    async def append_timeline_event(
        self,
        organization_id: UUID,
        incident_id: UUID,
        *,
        kind: TimelineEventKind,
        message: str,
        occurred_at: datetime,
        actor_user_id: UUID | None,
        metadata: dict[str, Any],
    ) -> TimelineEvent:
        model = TimelineEventModel(
            id=uuid4(),
            organization_id=organization_id,
            incident_id=incident_id,
            kind=kind.value,
            message=message,
            occurred_at=occurred_at,
            actor_user_id=actor_user_id,
            event_metadata=metadata,
        )
        self._session.add(model)
        enqueue_outbox(
            self._session,
            organization_id=organization_id,
            aggregate_type="timeline_event",
            aggregate_id=model.id,
            event_type=OutboxEventType.TIMELINE_EVENT_CREATED.value,
            payload={"incidentId": str(incident_id), "kind": kind.value},
        )
        await self._session.commit()
        return await self._required_timeline(organization_id, model.id)

    async def list_evidence(self, organization_id: UUID, incident_id: UUID) -> list[EvidenceItem]:
        models = (
            await self._session.scalars(
                select(EvidenceItemModel)
                .options(
                    joinedload(EvidenceItemModel.service).joinedload(ServiceModel.owning_team),
                    joinedload(EvidenceItemModel.created_by),
                )
                .where(
                    EvidenceItemModel.organization_id == organization_id,
                    EvidenceItemModel.incident_id == incident_id,
                )
                .order_by(
                    func.coalesce(EvidenceItemModel.occurred_at, EvidenceItemModel.created_at),
                    EvidenceItemModel.id,
                )
            )
        ).all()
        return [self._evidence(model) for model in models]

    async def create_evidence(
        self,
        organization_id: UUID,
        incident_id: UUID,
        *,
        service_id: UUID | None,
        source_type: EvidenceSourceType,
        title: str,
        content: str,
        external_url: str | None,
        occurred_at: datetime | None,
        metadata: dict[str, Any],
        created_by_user_id: UUID,
    ) -> EvidenceItem:
        model = EvidenceItemModel(
            id=uuid4(),
            organization_id=organization_id,
            incident_id=incident_id,
            service_id=service_id,
            source_type=source_type.value,
            title=title,
            content=content,
            external_url=external_url,
            occurred_at=occurred_at,
            evidence_metadata=metadata,
            created_by_user_id=created_by_user_id,
        )
        self._session.add(model)
        timeline_model = TimelineEventModel(
            id=uuid4(),
            organization_id=organization_id,
            incident_id=incident_id,
            kind=TimelineEventKind.EVIDENCE_ADDED.value,
            message=f"Evidence added: {title}",
            occurred_at=occurred_at or datetime.now().astimezone(),
            actor_user_id=created_by_user_id,
            event_metadata={"evidenceId": str(model.id), "sourceType": source_type.value},
        )
        self._session.add(timeline_model)
        enqueue_outbox(
            self._session,
            organization_id=organization_id,
            aggregate_type="evidence",
            aggregate_id=model.id,
            event_type=OutboxEventType.EVIDENCE_CREATED.value,
            payload={
                "incidentId": str(incident_id),
                "serviceId": str(service_id) if service_id else None,
                "sourceType": source_type.value,
            },
        )
        enqueue_outbox(
            self._session,
            organization_id=organization_id,
            aggregate_type="timeline_event",
            aggregate_id=timeline_model.id,
            event_type=OutboxEventType.TIMELINE_EVENT_CREATED.value,
            payload={
                "incidentId": str(incident_id),
                "kind": TimelineEventKind.EVIDENCE_ADDED.value,
            },
        )
        await self._session.commit()
        return await self._required_evidence(organization_id, model.id)

    @staticmethod
    def _timeline(model: TimelineEventModel) -> TimelineEvent:
        return TimelineEvent(
            model.id,
            model.organization_id,
            model.incident_id,
            TimelineEventKind(model.kind),
            model.message,
            model.occurred_at,
            model.actor_user_id,
            model.actor.display_name if model.actor else None,
            dict(model.event_metadata),
            model.created_at,
        )

    @staticmethod
    def _evidence(model: EvidenceItemModel) -> EvidenceItem:
        service = SqlAlchemyIncidentRepository._service(model.service) if model.service else None
        return EvidenceItem(
            model.id,
            model.organization_id,
            model.incident_id,
            service,
            EvidenceSourceType(model.source_type),
            model.title,
            model.content,
            model.external_url,
            model.occurred_at,
            dict(model.evidence_metadata),
            model.created_by_user_id,
            model.created_by.display_name,
            model.created_at,
            model.updated_at,
        )

    async def _required_timeline(self, organization_id: UUID, event_id: UUID) -> TimelineEvent:
        model = await self._session.scalar(
            select(TimelineEventModel)
            .options(joinedload(TimelineEventModel.actor))
            .where(
                TimelineEventModel.organization_id == organization_id,
                TimelineEventModel.id == event_id,
            )
        )
        if not model:
            raise IncidentConflictError("Timeline event could not be reloaded")
        return self._timeline(model)

    async def _required_evidence(self, organization_id: UUID, evidence_id: UUID) -> EvidenceItem:
        model = await self._session.scalar(
            select(EvidenceItemModel)
            .options(
                joinedload(EvidenceItemModel.service).joinedload(ServiceModel.owning_team),
                joinedload(EvidenceItemModel.created_by),
            )
            .where(
                EvidenceItemModel.organization_id == organization_id,
                EvidenceItemModel.id == evidence_id,
            )
        )
        if not model:
            raise IncidentConflictError("Evidence could not be reloaded")
        return self._evidence(model)
