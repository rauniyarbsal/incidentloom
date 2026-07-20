from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import ColumnElement, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from signalops.domain.outbox import OutboxEventType
from signalops.domain.service_catalog import (
    CatalogConflictError,
    LifecycleStatus,
    Service,
    ServiceTier,
    Team,
)
from signalops.infrastructure.database.models import ServiceModel, TeamModel
from signalops.infrastructure.repositories.outbox import enqueue_outbox


class SqlAlchemyServiceCatalogRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _team(model: TeamModel) -> Team:
        return Team(
            id=model.id,
            organization_id=model.organization_id,
            name=model.name,
            slug=model.slug,
            description=model.description,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    @classmethod
    def _service(cls, model: ServiceModel) -> Service:
        return Service(
            id=model.id,
            organization_id=model.organization_id,
            owning_team=cls._team(model.owning_team),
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

    async def list_teams(self, organization_id: UUID) -> list[Team]:
        statement = (
            select(TeamModel)
            .where(TeamModel.organization_id == organization_id)
            .order_by(TeamModel.name, TeamModel.id)
        )
        return [self._team(model) for model in (await self._session.scalars(statement)).all()]

    async def get_team(self, organization_id: UUID, team_id: UUID) -> Team | None:
        model = await self._session.scalar(
            select(TeamModel).where(
                TeamModel.organization_id == organization_id, TeamModel.id == team_id
            )
        )
        return self._team(model) if model else None

    async def create_team(
        self, organization_id: UUID, name: str, slug: str, description: str | None
    ) -> Team:
        model = TeamModel(
            organization_id=organization_id, name=name, slug=slug, description=description
        )
        self._session.add(model)
        await self._commit_or_conflict("A team with this slug already exists")
        await self._session.refresh(model)
        return self._team(model)

    async def list_services(
        self,
        organization_id: UUID,
        *,
        team_id: UUID | None,
        tier: ServiceTier | None,
        lifecycle_status: LifecycleStatus | None,
        query: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[Service], int]:
        filters: list[ColumnElement[bool]] = [ServiceModel.organization_id == organization_id]
        if team_id:
            filters.append(ServiceModel.owning_team_id == team_id)
        if tier:
            filters.append(ServiceModel.tier == tier.value)
        if lifecycle_status:
            filters.append(ServiceModel.lifecycle_status == lifecycle_status.value)
        if query:
            pattern = f"%{query.strip()}%"
            filters.append(
                or_(
                    ServiceModel.name.ilike(pattern),
                    ServiceModel.slug.ilike(pattern),
                    ServiceModel.description.ilike(pattern),
                )
            )
        total = await self._session.scalar(
            select(func.count()).select_from(ServiceModel).where(*filters)
        )
        statement = (
            select(ServiceModel)
            .options(joinedload(ServiceModel.owning_team))
            .where(*filters)
            .order_by(ServiceModel.name, ServiceModel.id)
            .offset(offset)
            .limit(limit)
        )
        models = (await self._session.scalars(statement)).all()
        return [self._service(model) for model in models], int(total or 0)

    async def get_service(self, organization_id: UUID, service_id: UUID) -> Service | None:
        model = await self._session.scalar(
            select(ServiceModel)
            .options(joinedload(ServiceModel.owning_team))
            .where(ServiceModel.organization_id == organization_id, ServiceModel.id == service_id)
        )
        return self._service(model) if model else None

    async def create_service(
        self,
        organization_id: UUID,
        *,
        owning_team_id: UUID,
        name: str,
        slug: str,
        description: str | None,
        tier: ServiceTier,
        lifecycle_status: LifecycleStatus,
        repository_url: str | None,
        runbook_url: str | None,
    ) -> Service:
        model = ServiceModel(
            id=uuid4(),
            organization_id=organization_id,
            owning_team_id=owning_team_id,
            name=name,
            slug=slug,
            description=description,
            tier=tier.value,
            lifecycle_status=lifecycle_status.value,
            repository_url=repository_url,
            runbook_url=runbook_url,
            version=1,
        )
        self._session.add(model)
        enqueue_outbox(
            self._session,
            organization_id=organization_id,
            aggregate_type="service",
            aggregate_id=model.id,
            event_type=OutboxEventType.SERVICE_CREATED.value,
            payload={"serviceId": str(model.id), "version": 1},
        )
        await self._commit_or_conflict("A service with this slug already exists")
        return await self._required_service(organization_id, model.id)

    async def update_service(
        self,
        organization_id: UUID,
        service_id: UUID,
        expected_version: int,
        values: dict[str, object],
    ) -> Service | None:
        normalized = {
            key: value.value if isinstance(value, ServiceTier | LifecycleStatus) else value
            for key, value in values.items()
        }
        result = await self._session.execute(
            update(ServiceModel)
            .where(
                ServiceModel.organization_id == organization_id,
                ServiceModel.id == service_id,
                ServiceModel.version == expected_version,
            )
            .values(**normalized, version=ServiceModel.version + 1)
        )
        if result.rowcount == 0:
            await self._session.rollback()
            return None
        enqueue_outbox(
            self._session,
            organization_id=organization_id,
            aggregate_type="service",
            aggregate_id=service_id,
            event_type=OutboxEventType.SERVICE_UPDATED.value,
            payload={
                "serviceId": str(service_id),
                "version": expected_version + 1,
                "changedFields": sorted(values),
            },
        )
        await self._commit_or_conflict("The service slug or version conflicts")
        return await self._required_service(organization_id, service_id)

    async def _required_service(self, organization_id: UUID, service_id: UUID) -> Service:
        service = await self.get_service(organization_id, service_id)
        if service is None:
            raise RuntimeError("Committed service could not be reloaded")
        return service

    async def _commit_or_conflict(self, detail: str) -> None:
        try:
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            raise CatalogConflictError(detail) from exc
