from __future__ import annotations

from fastapi import APIRouter, Request, Response, status

from signalops.application.authentication import SessionTokens
from signalops.domain.identity import AuthenticationError
from signalops.infrastructure.security import new_csrf_token
from signalops.infrastructure.settings import get_settings
from signalops.interfaces.api.auth_schemas import (
    CsrfTokenResponse,
    CurrentUserResponse,
    LoginRequest,
    TokenResponse,
)
from signalops.interfaces.api.dependencies import (
    AuthenticationServiceDependency,
    CsrfDependency,
    DemoRateLimiterDependency,
    PrincipalDependency,
)

router = APIRouter(tags=["identity"])


def _client_metadata(request: Request) -> tuple[str | None, str | None]:
    return request.headers.get("user-agent"), request.client.host if request.client else None


def _set_session_cookies(response: Response, tokens: SessionTokens, csrf_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        settings.refresh_cookie_name,
        tokens.refresh_token,
        httponly=True,
        expires=tokens.refresh_expires_at,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        domain=settings.cookie_domain,
        path="/api/v1/auth",
    )
    response.set_cookie(
        settings.csrf_cookie_name,
        csrf_token,
        httponly=False,
        expires=tokens.refresh_expires_at,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        domain=settings.cookie_domain,
        path="/",
    )


def _clear_session_cookies(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        settings.refresh_cookie_name,
        path="/api/v1/auth",
        domain=settings.cookie_domain,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    response.delete_cookie(
        settings.csrf_cookie_name,
        path="/",
        domain=settings.cookie_domain,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )


def _token_response(tokens: SessionTokens, csrf_token: str) -> TokenResponse:
    return TokenResponse(
        access_token=tokens.access_token,
        expires_in=tokens.access_expires_in,
        csrf_token=csrf_token,
        user=CurrentUserResponse.from_principal(tokens.principal),
    )


@router.get("/auth/csrf", response_model=CsrfTokenResponse)
async def csrf_token(response: Response) -> CsrfTokenResponse:
    settings = get_settings()
    token = new_csrf_token()
    response.set_cookie(
        settings.csrf_cookie_name,
        token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        domain=settings.cookie_domain,
        path="/",
        max_age=600,
    )
    return CsrfTokenResponse(csrf_token=token)


@router.post("/auth/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    authentication: AuthenticationServiceDependency,
    limiter: DemoRateLimiterDependency,
) -> TokenResponse:
    user_agent, ip_address = _client_metadata(request)
    identity = f"{ip_address or 'unknown'}:{payload.email}"
    settings = get_settings()
    await limiter.ensure_available("login-failure", identity, settings.rate_limit_login_failures)
    try:
        tokens = await authentication.login(
            str(payload.email), payload.password, user_agent, ip_address
        )
    except AuthenticationError:
        await limiter.consume("login-failure", identity, settings.rate_limit_login_failures)
        raise
    csrf_token = new_csrf_token()
    _set_session_cookies(response, tokens, csrf_token)
    return _token_response(tokens, csrf_token)


@router.post("/auth/refresh", response_model=TokenResponse)
async def refresh(
    request: Request,
    response: Response,
    _csrf: CsrfDependency,
    authentication: AuthenticationServiceDependency,
) -> TokenResponse:
    settings = get_settings()
    refresh_token = request.cookies.get(settings.refresh_cookie_name, "")
    user_agent, ip_address = _client_metadata(request)
    tokens = await authentication.refresh(refresh_token, user_agent, ip_address)
    csrf_token = new_csrf_token()
    _set_session_cookies(response, tokens, csrf_token)
    return _token_response(tokens, csrf_token)


@router.post(
    "/auth/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    response_model=None,
)
async def logout(
    request: Request,
    response: Response,
    _csrf: CsrfDependency,
    authentication: AuthenticationServiceDependency,
) -> None:
    refresh_token = request.cookies.get(get_settings().refresh_cookie_name, "")
    await authentication.logout(refresh_token)
    _clear_session_cookies(response)


@router.get("/me", response_model=CurrentUserResponse)
async def current_user(principal: PrincipalDependency) -> CurrentUserResponse:
    return CurrentUserResponse.from_principal(principal)
