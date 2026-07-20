from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher as Argon2Hasher
from argon2.exceptions import InvalidHashError, VerificationError

from signalops.domain.identity import AuthenticationError, Principal
from signalops.infrastructure.settings import Settings


class Argon2PasswordHasher:
    def __init__(self) -> None:
        self._hasher = Argon2Hasher(time_cost=3, memory_cost=65536, parallelism=2)

    def hash(self, password: str) -> str:
        return self._hasher.hash(password)

    def verify(self, password_hash: str, password: str) -> bool:
        try:
            return self._hasher.verify(password_hash, password)
        except (VerificationError, InvalidHashError):
            return False


class JwtAccessTokenCodec:
    def __init__(self, settings: Settings) -> None:
        self._secret = settings.access_token_secret
        self._issuer = settings.token_issuer
        self._minutes = settings.access_token_minutes

    def encode(self, principal: Principal) -> tuple[str, int]:
        now = datetime.now(UTC)
        expires = now + timedelta(minutes=self._minutes)
        payload = {
            "iss": self._issuer,
            "sub": str(principal.user_id),
            "membership_id": str(principal.membership_id),
            "organization_id": str(principal.organization_id),
            "role": principal.role.value,
            "iat": now,
            "exp": expires,
            "jti": str(uuid4()),
        }
        return jwt.encode(payload, self._secret, algorithm="HS256"), self._minutes * 60

    def decode(self, token: str) -> tuple[UUID, UUID]:
        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=["HS256"],
                issuer=self._issuer,
                options={"require": ["exp", "iat", "iss", "sub", "membership_id"]},
            )
            return UUID(payload["sub"]), UUID(payload["membership_id"])
        except (jwt.PyJWTError, ValueError, KeyError) as exc:
            raise AuthenticationError("Invalid or expired access token") from exc


def new_refresh_secret() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)
