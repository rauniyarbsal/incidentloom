from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from signalops.domain.identity import Principal


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        local, separator, domain = normalized.partition("@")
        if not separator or not local or "." not in domain:
            raise ValueError("A valid email address is required")
        return normalized


class OrganizationResponse(BaseModel):
    id: UUID
    name: str
    slug: str


class CurrentUserResponse(BaseModel):
    id: UUID
    email: str
    display_name: str = Field(serialization_alias="displayName")
    role: Literal["viewer", "responder", "admin"]
    capabilities: list[str]
    organization: OrganizationResponse

    @classmethod
    def from_principal(cls, principal: Principal) -> CurrentUserResponse:
        return cls(
            id=principal.user_id,
            email=principal.email,
            display_name=principal.display_name,
            role=principal.role.value,
            capabilities=sorted(capability.value for capability in principal.capabilities),
            organization=OrganizationResponse(
                id=principal.organization_id,
                name=principal.organization_name,
                slug=principal.organization_slug,
            ),
        )


class TokenResponse(BaseModel):
    access_token: str = Field(serialization_alias="accessToken")
    token_type: Literal["Bearer"] = Field(default="Bearer", serialization_alias="tokenType")
    expires_in: int = Field(serialization_alias="expiresIn")
    csrf_token: str = Field(serialization_alias="csrfToken")
    user: CurrentUserResponse


class CsrfTokenResponse(BaseModel):
    csrf_token: str = Field(serialization_alias="csrfToken")
