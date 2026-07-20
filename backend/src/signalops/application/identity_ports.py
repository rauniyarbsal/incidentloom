from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from signalops.domain.identity import Principal


@dataclass(frozen=True, slots=True)
class LoginIdentity:
    principal: Principal
    password_hash: str
    active: bool


@dataclass(frozen=True, slots=True)
class RefreshSession:
    id: UUID
    user_id: UUID
    membership_id: UUID
    family_id: UUID
    token_hash: str
    expires_at: datetime
    revoked_at: datetime | None


class IdentityRepository(Protocol):
    async def find_login_identity(self, email: str) -> LoginIdentity | None: ...
    async def get_principal(self, user_id: UUID, membership_id: UUID) -> Principal | None: ...
    async def get_refresh_session(self, session_id: UUID) -> RefreshSession | None: ...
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
    ) -> None: ...
    async def rotate_refresh_session(
        self, old_session_id: UUID, new_session_id: UUID, revoked_at: datetime
    ) -> None: ...
    async def revoke_refresh_session(self, session_id: UUID, revoked_at: datetime) -> None: ...
    async def revoke_refresh_family(self, family_id: UUID, revoked_at: datetime) -> None: ...
    async def commit(self) -> None: ...


class PasswordHasher(Protocol):
    def hash(self, password: str) -> str: ...
    def verify(self, password_hash: str, password: str) -> bool: ...


class AccessTokenCodec(Protocol):
    def encode(self, principal: Principal) -> tuple[str, int]: ...
    def decode(self, token: str) -> tuple[UUID, UUID]: ...
