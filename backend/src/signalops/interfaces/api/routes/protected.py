from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from signalops.application.authentication import AuthenticationService
from signalops.domain.identity import Capability
from signalops.interfaces.api.dependencies import (
    OrganizationContextDependency,
    PrincipalDependency,
)

router = APIRouter(prefix="/protected", tags=["identity"])


class ProtectedResponse(BaseModel):
    message: str
    organization_id: str


@router.get("", response_model=ProtectedResponse)
async def protected_example(
    principal: PrincipalDependency, organization_id: OrganizationContextDependency
) -> ProtectedResponse:
    return ProtectedResponse(
        message=f"Authenticated as {principal.email}", organization_id=str(organization_id)
    )


@router.get("/admin", response_model=ProtectedResponse)
async def admin_example(
    principal: PrincipalDependency, organization_id: OrganizationContextDependency
) -> ProtectedResponse:
    AuthenticationService.require(principal, Capability.MANAGE_ORGANIZATION)
    return ProtectedResponse(
        message="Administrator access granted", organization_id=str(organization_id)
    )
