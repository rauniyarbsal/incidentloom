from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from signalops.application.identity_ports import LoginIdentity, RefreshSession
from signalops.domain.identity import Principal, Role
from signalops.infrastructure.database.models import (
    MembershipModel,
    OrganizationModel,
    RefreshSessionModel,
    UserModel,
)


class SqlAlchemyIdentityRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def _principal(
        self, user: UserModel, membership: MembershipModel, org: OrganizationModel
    ) -> Principal:
        return Principal(
            user_id=user.id,
            organization_id=org.id,
            membership_id=membership.id,
            email=user.email,
            display_name=user.display_name,
            organization_name=org.name,
            organization_slug=org.slug,
            role=Role(membership.role),
        )

    async def find_login_identity(self, email: str) -> LoginIdentity | None:
        statement = (
            select(UserModel, MembershipModel, OrganizationModel)
            .join(MembershipModel, MembershipModel.user_id == UserModel.id)
            .join(OrganizationModel, OrganizationModel.id == MembershipModel.organization_id)
            .where(UserModel.email == email.lower())
            .order_by(MembershipModel.created_at)
            .limit(1)
        )
        row = (await self._session.execute(statement)).one_or_none()
        if row is None:
            return None
        user, membership, organization = row.tuple()
        return LoginIdentity(
            principal=self._principal(user, membership, organization),
            password_hash=user.password_hash,
            active=user.is_active,
        )

    async def get_principal(self, user_id: UUID, membership_id: UUID) -> Principal | None:
        statement = (
            select(UserModel, MembershipModel, OrganizationModel)
            .join(MembershipModel, MembershipModel.user_id == UserModel.id)
            .join(OrganizationModel, OrganizationModel.id == MembershipModel.organization_id)
            .where(
                UserModel.id == user_id,
                MembershipModel.id == membership_id,
                UserModel.is_active.is_(True),
            )
        )
        row = (await self._session.execute(statement)).one_or_none()
        if row is None:
            return None
        user, membership, organization = row.tuple()
        return self._principal(user, membership, organization)

    async def get_refresh_session(self, session_id: UUID) -> RefreshSession | None:
        model = await self._session.get(RefreshSessionModel, session_id)
        if model is None:
            return None
        return RefreshSession(
            id=model.id,
            user_id=model.user_id,
            membership_id=model.membership_id,
            family_id=model.family_id,
            token_hash=model.token_hash,
            expires_at=model.expires_at,
            revoked_at=model.revoked_at,
        )

    async def create_refresh_session(
        self,
        *,
        session_id: UUID,
        user_id: UUID,
        membership_id: UUID,
        family_id: UUID,
        token_hash: str,
        expires_at: datetime,
        user_agent: str | None,
        ip_address: str | None,
    ) -> None:
        self._session.add(
            RefreshSessionModel(
                id=session_id,
                user_id=user_id,
                membership_id=membership_id,
                family_id=family_id,
                token_hash=token_hash,
                expires_at=expires_at,
                user_agent=user_agent,
                ip_address=ip_address,
            )
        )

    async def rotate_refresh_session(
        self, old_session_id: UUID, new_session_id: UUID, revoked_at: datetime
    ) -> None:
        await self._session.execute(
            update(RefreshSessionModel)
            .where(RefreshSessionModel.id == old_session_id)
            .values(revoked_at=revoked_at, replaced_by_id=new_session_id)
        )

    async def revoke_refresh_session(self, session_id: UUID, revoked_at: datetime) -> None:
        await self._session.execute(
            update(RefreshSessionModel)
            .where(RefreshSessionModel.id == session_id, RefreshSessionModel.revoked_at.is_(None))
            .values(revoked_at=revoked_at)
        )

    async def revoke_refresh_family(self, family_id: UUID, revoked_at: datetime) -> None:
        await self._session.execute(
            update(RefreshSessionModel)
            .where(
                RefreshSessionModel.family_id == family_id, RefreshSessionModel.revoked_at.is_(None)
            )
            .values(revoked_at=revoked_at)
        )

    async def commit(self) -> None:
        await self._session.commit()
