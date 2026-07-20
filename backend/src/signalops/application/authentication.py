from __future__ import annotations

import hmac
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from signalops.application.identity_ports import (
    AccessTokenCodec,
    IdentityRepository,
    PasswordHasher,
)
from signalops.domain.identity import AuthenticationError, Capability, Principal
from signalops.infrastructure.security import hash_refresh_secret, new_refresh_secret


@dataclass(frozen=True, slots=True)
class SessionTokens:
    access_token: str
    access_expires_in: int
    refresh_token: str
    refresh_expires_at: datetime
    principal: Principal


class AuthenticationService:
    def __init__(
        self,
        repository: IdentityRepository,
        password_hasher: PasswordHasher,
        token_codec: AccessTokenCodec,
        refresh_days: int,
    ) -> None:
        self._repository = repository
        self._password_hasher = password_hasher
        self._token_codec = token_codec
        self._refresh_days = refresh_days

    async def login(
        self, email: str, password: str, user_agent: str | None, ip_address: str | None
    ) -> SessionTokens:
        identity = await self._repository.find_login_identity(email.strip().lower())
        if (
            identity is None
            or not identity.active
            or not self._password_hasher.verify(identity.password_hash, password)
        ):
            raise AuthenticationError("Invalid email or password")
        return await self._issue_session(
            identity.principal, uuid4(), user_agent=user_agent, ip_address=ip_address
        )

    async def refresh(
        self, encoded_refresh_token: str, user_agent: str | None, ip_address: str | None
    ) -> SessionTokens:
        session_id, secret = self._parse_refresh_token(encoded_refresh_token)
        session = await self._repository.get_refresh_session(session_id)
        now = datetime.now(UTC)
        if session is None:
            raise AuthenticationError("Invalid refresh session")
        if session.revoked_at is not None:
            await self._repository.revoke_refresh_family(session.family_id, now)
            await self._repository.commit()
            raise AuthenticationError("Refresh token reuse detected")
        if session.expires_at <= now or not hmac.compare_digest(
            session.token_hash, hash_refresh_secret(secret)
        ):
            await self._repository.revoke_refresh_session(session.id, now)
            await self._repository.commit()
            raise AuthenticationError("Invalid or expired refresh session")
        principal = await self._repository.get_principal(session.user_id, session.membership_id)
        if principal is None:
            await self._repository.revoke_refresh_family(session.family_id, now)
            await self._repository.commit()
            raise AuthenticationError("User or membership is unavailable")
        next_session_id = uuid4()
        await self._repository.rotate_refresh_session(session.id, next_session_id, now)
        return await self._issue_session(
            principal,
            session.family_id,
            session_id=next_session_id,
            user_agent=user_agent,
            ip_address=ip_address,
        )

    async def logout(self, encoded_refresh_token: str) -> None:
        try:
            session_id, _secret = self._parse_refresh_token(encoded_refresh_token)
        except AuthenticationError:
            return
        await self._repository.revoke_refresh_session(session_id, datetime.now(UTC))
        await self._repository.commit()

    async def authenticate_access_token(self, token: str) -> Principal:
        user_id, membership_id = self._token_codec.decode(token)
        principal = await self._repository.get_principal(user_id, membership_id)
        if principal is None:
            raise AuthenticationError("User or membership is unavailable")
        return principal

    @staticmethod
    def require(principal: Principal, capability: Capability) -> Principal:
        if capability not in principal.capabilities:
            from signalops.domain.identity import AuthorizationError

            raise AuthorizationError(f"Capability required: {capability.value}")
        return principal

    async def _issue_session(
        self,
        principal: Principal,
        family_id: UUID,
        *,
        session_id: UUID | None = None,
        user_agent: str | None,
        ip_address: str | None,
    ) -> SessionTokens:
        created_session_id = session_id or uuid4()
        refresh_secret = new_refresh_secret()
        expires_at = datetime.now(UTC) + timedelta(days=self._refresh_days)
        await self._repository.create_refresh_session(
            session_id=created_session_id,
            user_id=principal.user_id,
            membership_id=principal.membership_id,
            family_id=family_id,
            token_hash=hash_refresh_secret(refresh_secret),
            expires_at=expires_at,
            user_agent=user_agent[:512] if user_agent else None,
            ip_address=ip_address,
        )
        await self._repository.commit()
        access_token, access_expires_in = self._token_codec.encode(principal)
        return SessionTokens(
            access_token=access_token,
            access_expires_in=access_expires_in,
            refresh_token=f"{created_session_id}.{refresh_secret}",
            refresh_expires_at=expires_at,
            principal=principal,
        )

    @staticmethod
    def _parse_refresh_token(token: str) -> tuple[UUID, str]:
        try:
            session_id, secret = token.split(".", 1)
            if not secret:
                raise ValueError
            return UUID(session_id), secret
        except (ValueError, AttributeError) as exc:
            raise AuthenticationError("Invalid refresh token") from exc
