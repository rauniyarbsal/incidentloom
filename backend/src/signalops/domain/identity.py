from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


class Role(StrEnum):
    VIEWER = "viewer"
    RESPONDER = "responder"
    ADMIN = "admin"


class Capability(StrEnum):
    VIEW_ORGANIZATION = "view:organization"
    VIEW_SERVICES = "view:services"
    VIEW_INCIDENTS = "view:incidents"
    VIEW_RUNBOOKS = "view:runbooks"
    RESPOND = "respond"
    MANAGE_ORGANIZATION = "manage:organization"
    MANAGE_SERVICES = "manage:services"
    MANAGE_INCIDENTS = "manage:incidents"
    MANAGE_RUNBOOKS = "manage:runbooks"


ROLE_CAPABILITIES: dict[Role, frozenset[Capability]] = {
    Role.VIEWER: frozenset(
        {
            Capability.VIEW_ORGANIZATION,
            Capability.VIEW_SERVICES,
            Capability.VIEW_INCIDENTS,
            Capability.VIEW_RUNBOOKS,
        }
    ),
    Role.RESPONDER: frozenset(
        {
            Capability.VIEW_ORGANIZATION,
            Capability.VIEW_SERVICES,
            Capability.VIEW_INCIDENTS,
            Capability.VIEW_RUNBOOKS,
            Capability.MANAGE_INCIDENTS,
            Capability.RESPOND,
        }
    ),
    Role.ADMIN: frozenset(Capability),
}


@dataclass(frozen=True, slots=True)
class Principal:
    user_id: UUID
    organization_id: UUID
    membership_id: UUID
    email: str
    display_name: str
    organization_name: str
    organization_slug: str
    role: Role

    @property
    def capabilities(self) -> frozenset[Capability]:
        return ROLE_CAPABILITIES[self.role]


class AuthenticationError(Exception):
    """Credentials or session state cannot be authenticated."""


class AuthorizationError(Exception):
    """An authenticated principal lacks the required capability."""


class CsrfError(Exception):
    """A cookie-authenticated mutation lacks a valid CSRF token."""
