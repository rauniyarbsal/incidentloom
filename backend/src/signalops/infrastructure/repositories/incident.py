from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import ColumnElement, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from signalops.domain.incident import (
    AffectedService,
    Incident,
    IncidentConflictError,
    IncidentStatus,
    Severity,
)
from signalops.domain.outbox import OutboxEventType
from signalops.domain.service_catalog import LifecycleStatus, Service, ServiceTier, Team
from signalops.infrastructure.database.models import (
    IncidentModel,
    IncidentServiceModel,
    ServiceModel,
    TimelineEventModel,
)
from signalops.infrastructure.repositories.outbox import enqueue_outbox


class SqlAlchemyIncidentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _service(model: ServiceModel) -> Service:
        team = model.owning_team
        return Service(
            id=model.id,
            organization_id=model.organization_id,
            owning_team=Team(
                id=team.id,
                organization_id=team.organization_id,
                name=team.name,
                slug=team.slug,
                description=team.description,
                created_at=team.created_at,
                updated_at=team.updated_at,
            ),
            name=model.name,
            slug=model.slug,
            description=model.description,
            tier=ServiceTier(model.tier),
            lifecycle_status=LifecycleStatus(model.lifecycle_status),
            repository_url=model.repository_url,
            runbook_url=model.runbook_url,
            created_at=model.created_at,
            updated_at=model.updated_at,
            version=model.version,
        )

    @classmethod
    def _incident(cls, model: IncidentModel) -> Incident:
        return Incident(
            id=model.id,
            organization_id=model.organization_id,
            number=model.number,
            title=model.title,
            description=model.description,
            severity=Severity(model.severity),
            status=IncidentStatus(model.status),
            impact=model.impact,
            commander_user_id=model.commander_user_id,
            started_at=model.started_at,
            detected_at=model.detected_at,
            mitigated_at=model.mitigated_at,
            resolved_at=model.resolved_at,
            closed_at=model.closed_at,
            created_by_user_id=model.created_by_user_id,
            affected_services=tuple(
                AffectedService(cls._service(link.service), link.impact)
                for link in model.affected_services
            ),
            version=model.version,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    @staticmethod
    def _options() -> Any:
        return (
            selectinload(IncidentModel.affected_services)
            .joinedload(IncidentServiceModel.service)
            .joinedload(ServiceModel.owning_team)
        )

    async def services_exist(self, organization_id: UUID, service_ids: set[UUID]) -> bool:
        if not service_ids:
            return True
        count = await self._session.scalar(
            select(func.count())
            .select_from(ServiceModel)
            .where(
                ServiceModel.organization_id == organization_id, ServiceModel.id.in_(service_ids)
            )
        )
        return count == len(service_ids)

    async def list_incidents(
        self,
        organization_id: UUID,
        *,
        severity: Severity | None,
        status: IncidentStatus | None,
        query: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[Incident], int]:
        filters: list[ColumnElement[bool]] = [IncidentModel.organization_id == organization_id]
        if severity:
            filters.append(IncidentModel.severity == severity.value)
        if status:
            filters.append(IncidentModel.status == status.value)
        if query:
            pattern = f"%{query.strip()}%"
            filters.append(
                or_(
                    IncidentModel.title.ilike(pattern),
                    IncidentModel.description.ilike(pattern),
                    IncidentModel.impact.ilike(pattern),
                )
            )
        total = await self._session.scalar(
            select(func.count()).select_from(IncidentModel).where(*filters)
        )
        statement = (
            select(IncidentModel)
            .options(self._options())
            .where(*filters)
            .order_by(IncidentModel.created_at.desc(), IncidentModel.id)
            .offset(offset)
            .limit(limit)
        )
        models = (await self._session.scalars(statement)).all()
        return [self._incident(model) for model in models], int(total or 0)

    async def get_incident(self, organization_id: UUID, incident_id: UUID) -> Incident | None:
        model = await self._session.scalar(
            select(IncidentModel)
            .options(self._options())
            .where(
                IncidentModel.organization_id == organization_id, IncidentModel.id == incident_id
            )
        )
        return self._incident(model) if model else None

    async def create_incident(
        self,
        organization_id: UUID,
        *,
        title: str,
        description: str | None,
        severity: Severity,
        impact: str | None,
        commander_user_id: UUID | None,
        started_at: datetime,
        detected_at: datetime,
        created_by_user_id: UUID,
        affected_services: list[tuple[UUID, str | None]],
    ) -> Incident:
        await self._session.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(str(organization_id), 0)))
        )
        current_number = await self._session.scalar(
            select(func.coalesce(func.max(IncidentModel.number), 0)).where(
                IncidentModel.organization_id == organization_id
            )
        )
        number = int(current_number or 0) + 1
        model = IncidentModel(
            id=uuid4(),
            organization_id=organization_id,
            number=number,
            title=title,
            description=description,
            severity=severity.value,
            status=IncidentStatus.TRIGGERED.value,
            impact=impact,
            commander_user_id=commander_user_id,
            started_at=started_at,
            detected_at=detected_at,
            created_by_user_id=created_by_user_id,
            version=1,
            affected_services=[
                IncidentServiceModel(
                    organization_id=organization_id, service_id=service_id, impact=service_impact
                )
                for service_id, service_impact in affected_services
            ],
        )
        self._session.add(model)
        enqueue_outbox(
            self._session,
            organization_id=organization_id,
            aggregate_type="incident",
            aggregate_id=model.id,
            event_type=OutboxEventType.INCIDENT_CREATED.value,
            payload={"incidentId": str(model.id), "number": number},
        )
        await self._commit()
        return await self._required(organization_id, model.id)

    async def update_incident(
        self,
        organization_id: UUID,
        incident_id: UUID,
        expected_version: int,
        values: dict[str, object],
        affected_services: list[tuple[UUID, str | None]] | None,
        timeline_event: tuple[str, str, datetime, UUID | None, dict[str, object]] | None = None,
    ) -> Incident | None:
        normalized = {
            key: value.value if isinstance(value, Severity | IncidentStatus) else value
            for key, value in values.items()
        }
        result = await self._session.execute(
            update(IncidentModel)
            .where(
                IncidentModel.organization_id == organization_id,
                IncidentModel.id == incident_id,
                IncidentModel.version == expected_version,
            )
            .values(**normalized, version=IncidentModel.version + 1)
        )
        if result.rowcount == 0:
            await self._session.rollback()
            return None
        if affected_services is not None:
            await self._session.execute(
                delete(IncidentServiceModel).where(
                    IncidentServiceModel.organization_id == organization_id,
                    IncidentServiceModel.incident_id == incident_id,
                )
            )
            self._session.add_all(
                [
                    IncidentServiceModel(
                        incident_id=incident_id,
                        organization_id=organization_id,
                        service_id=service_id,
                        impact=service_impact,
                    )
                    for service_id, service_impact in affected_services
                ]
            )
        outbox_type = OutboxEventType.INCIDENT_UPDATED
        if timeline_event:
            kind, message, occurred_at, actor_user_id, metadata = timeline_event
            timeline_model = TimelineEventModel(
                id=uuid4(),
                organization_id=organization_id,
                incident_id=incident_id,
                kind=kind,
                message=message,
                occurred_at=occurred_at,
                actor_user_id=actor_user_id,
                event_metadata=metadata,
            )
            self._session.add(timeline_model)
            enqueue_outbox(
                self._session,
                organization_id=organization_id,
                aggregate_type="timeline_event",
                aggregate_id=timeline_model.id,
                event_type=OutboxEventType.TIMELINE_EVENT_CREATED.value,
                payload={"incidentId": str(incident_id), "kind": kind},
            )
            outbox_type = OutboxEventType.INCIDENT_TRANSITIONED
        enqueue_outbox(
            self._session,
            organization_id=organization_id,
            aggregate_type="incident",
            aggregate_id=incident_id,
            event_type=outbox_type.value,
            payload={
                "incidentId": str(incident_id),
                "version": expected_version + 1,
                "changedFields": sorted(values),
            },
        )
        await self._commit()
        return await self._required(organization_id, incident_id)

    async def _required(self, organization_id: UUID, incident_id: UUID) -> Incident:
        incident = await self.get_incident(organization_id, incident_id)
        if incident is None:
            raise RuntimeError("Committed incident could not be reloaded")
        return incident

    async def _commit(self) -> None:
        try:
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            raise IncidentConflictError("Incident persistence conflict") from exc
