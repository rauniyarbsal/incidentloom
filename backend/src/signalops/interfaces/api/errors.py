from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from signalops.domain.ai import AIConflictError, AINotFoundError, AIQuotaExceededError
from signalops.domain.identity import AuthenticationError, AuthorizationError, CsrfError
from signalops.domain.incident import (
    IncidentConflictError,
    IncidentNotFoundError,
    InvalidIncidentTransition,
)
from signalops.domain.knowledge import KnowledgeConflictError, KnowledgeNotFoundError
from signalops.domain.outbox import OutboxConflictError, OutboxNotFoundError
from signalops.domain.search import (
    InvalidSearchError,
    SemanticRetrievalUnavailableError,
    SemanticSearchQuotaExceededError,
)
from signalops.domain.semantic import SemanticIndexConflictError, SemanticIndexNotFoundError
from signalops.domain.service_catalog import CatalogConflictError, CatalogNotFoundError
from signalops.infrastructure.rate_limits import RateLimitExceeded, RateLimitUnavailable
from signalops.interfaces.api.schemas import ProblemDetail


def _problem(request: Request, status: int, title: str, detail: str, code: str) -> JSONResponse:
    payload = ProblemDetail(
        title=title,
        status=status,
        detail=detail,
        instance=request.url.path,
        code=code,
        request_id=getattr(request.state, "request_id", "unavailable"),
    )
    return JSONResponse(
        status_code=status,
        content=payload.model_dump(by_alias=True),
        media_type="application/problem+json",
    )


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RateLimitExceeded)
    async def rate_limit_exceeded(request: Request, exc: RateLimitExceeded) -> JSONResponse:
        response = _problem(request, 429, "Rate limit exceeded", str(exc), "rate_limit_exceeded")
        response.headers["Retry-After"] = "60"
        return response

    @app.exception_handler(RateLimitUnavailable)
    async def rate_limit_unavailable(request: Request, exc: RateLimitUnavailable) -> JSONResponse:
        return _problem(
            request,
            503,
            "Demo safety service unavailable",
            str(exc),
            "rate_limit_unavailable",
        )

    @app.exception_handler(AINotFoundError)
    async def ai_not_found(request: Request, exc: AINotFoundError) -> JSONResponse:
        return _problem(request, 404, "AI resource not found", str(exc), "not_found")

    @app.exception_handler(AIConflictError)
    async def ai_conflict(request: Request, exc: AIConflictError) -> JSONResponse:
        return _problem(request, 409, "AI generation conflict", str(exc), "conflict")

    @app.exception_handler(AIQuotaExceededError)
    async def ai_quota_exceeded(request: Request, exc: AIQuotaExceededError) -> JSONResponse:
        response = _problem(request, 429, "Rate limit exceeded", str(exc), "rate_limit_exceeded")
        retry_after = max(1, int(round(exc.retry_after_seconds or 60)))
        response.headers["Retry-After"] = str(retry_after)
        return response

    @app.exception_handler(SemanticSearchQuotaExceededError)
    async def semantic_search_quota_exceeded(
        request: Request, exc: SemanticSearchQuotaExceededError
    ) -> JSONResponse:
        response = _problem(request, 429, "Rate limit exceeded", str(exc), "rate_limit_exceeded")
        retry_after = max(1, int(round(exc.retry_after_seconds or 60)))
        response.headers["Retry-After"] = str(retry_after)
        return response

    @app.exception_handler(SemanticRetrievalUnavailableError)
    async def semantic_search_unavailable(
        request: Request, exc: SemanticRetrievalUnavailableError
    ) -> JSONResponse:
        return _problem(
            request,
            503,
            "Semantic search unavailable",
            str(exc),
            "semantic_search_unavailable",
        )

    @app.exception_handler(SemanticIndexNotFoundError)
    async def semantic_not_found(request: Request, exc: SemanticIndexNotFoundError) -> JSONResponse:
        return _problem(request, 404, "Semantic index not found", str(exc), "not_found")

    @app.exception_handler(SemanticIndexConflictError)
    async def semantic_conflict(request: Request, exc: SemanticIndexConflictError) -> JSONResponse:
        return _problem(request, 409, "Semantic index conflict", str(exc), "conflict")

    @app.exception_handler(OutboxNotFoundError)
    async def outbox_not_found(request: Request, exc: OutboxNotFoundError) -> JSONResponse:
        return _problem(request, 404, "Outbox event not found", str(exc), "not_found")

    @app.exception_handler(OutboxConflictError)
    async def outbox_conflict(request: Request, exc: OutboxConflictError) -> JSONResponse:
        return _problem(request, 409, "Outbox event conflict", str(exc), "conflict")

    @app.exception_handler(InvalidSearchError)
    async def invalid_search(request: Request, exc: InvalidSearchError) -> JSONResponse:
        return _problem(request, 400, "Invalid search", str(exc), "invalid_search")

    @app.exception_handler(KnowledgeNotFoundError)
    async def knowledge_not_found(request: Request, exc: KnowledgeNotFoundError) -> JSONResponse:
        return _problem(request, 404, "Resource not found", str(exc), "not_found")

    @app.exception_handler(KnowledgeConflictError)
    async def knowledge_conflict(request: Request, exc: KnowledgeConflictError) -> JSONResponse:
        return _problem(request, 409, "Resource conflict", str(exc), "conflict")

    @app.exception_handler(IncidentNotFoundError)
    async def incident_not_found(request: Request, exc: IncidentNotFoundError) -> JSONResponse:
        return _problem(request, 404, "Resource not found", str(exc), "not_found")

    @app.exception_handler(IncidentConflictError)
    async def incident_conflict(request: Request, exc: IncidentConflictError) -> JSONResponse:
        return _problem(request, 409, "Resource conflict", str(exc), "conflict")

    @app.exception_handler(InvalidIncidentTransition)
    async def invalid_transition(request: Request, exc: InvalidIncidentTransition) -> JSONResponse:
        return _problem(
            request, 409, "Invalid lifecycle transition", str(exc), "invalid_transition"
        )

    @app.exception_handler(CatalogNotFoundError)
    async def catalog_not_found(request: Request, exc: CatalogNotFoundError) -> JSONResponse:
        return _problem(request, 404, "Resource not found", str(exc), "not_found")

    @app.exception_handler(CatalogConflictError)
    async def catalog_conflict(request: Request, exc: CatalogConflictError) -> JSONResponse:
        return _problem(request, 409, "Resource conflict", str(exc), "conflict")

    @app.exception_handler(AuthenticationError)
    async def authentication_error(request: Request, exc: AuthenticationError) -> JSONResponse:
        return _problem(request, 401, "Authentication required", str(exc), "authentication_failed")

    @app.exception_handler(AuthorizationError)
    async def authorization_error(request: Request, exc: AuthorizationError) -> JSONResponse:
        return _problem(request, 403, "Permission denied", str(exc), "permission_denied")

    @app.exception_handler(CsrfError)
    async def csrf_error(request: Request, exc: CsrfError) -> JSONResponse:
        return _problem(request, 403, "CSRF validation failed", str(exc), "csrf_failed")

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        return _problem(request, exc.status_code, "Request failed", str(exc.detail), "http_error")

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _problem(request, 422, "Validation failed", str(exc), "validation_error")

    @app.exception_handler(Exception)
    async def unhandled_error(request: Request, _exc: Exception) -> JSONResponse:
        return _problem(
            request,
            500,
            "Internal server error",
            "An unexpected error occurred. Use the request ID when contacting support.",
            "internal_error",
        )
