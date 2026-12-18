from __future__ import annotations

import hmac
from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Annotated, cast
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from signalops.application.ai import AIService
from signalops.application.authentication import AuthenticationService
from signalops.application.health import HealthService
from signalops.application.incident import IncidentService
from signalops.application.investigation import InvestigationService
from signalops.application.knowledge import KnowledgeService
from signalops.application.outbox import OutboxOperationsService
from signalops.application.search import SearchService
from signalops.application.semantic import SemanticOperationsService
from signalops.application.service_catalog import ServiceCatalogService
from signalops.domain.identity import AuthenticationError, AuthorizationError, CsrfError, Principal
from signalops.infrastructure.ai_providers import OpenAICompatibleProvider, create_ai_provider
from signalops.infrastructure.database.session import engine, get_session
from signalops.infrastructure.embeddings import (
    GeminiEmbeddingProvider,
    OpenAIEmbeddingProvider,
    create_embedding_provider,
)
from signalops.infrastructure.qdrant import QdrantVectorStore
from signalops.infrastructure.rate_limits import (
    DemoRateLimiter,
    RedisAIGenerationQuota,
    RedisSemanticSearchQuota,
)
from signalops.infrastructure.repositories.ai import SqlAlchemyAIRepository
from signalops.infrastructure.repositories.identity import SqlAlchemyIdentityRepository
from signalops.infrastructure.repositories.incident import SqlAlchemyIncidentRepository
from signalops.infrastructure.repositories.investigation import SqlAlchemyInvestigationRepository
from signalops.infrastructure.repositories.knowledge import SqlAlchemyKnowledgeRepository
from signalops.infrastructure.repositories.outbox import SqlAlchemyOutboxRepository
from signalops.infrastructure.repositories.search import SqlAlchemySearchRepository
from signalops.infrastructure.repositories.semantic import SqlAlchemySemanticRepository
from signalops.infrastructure.repositories.service_catalog import SqlAlchemyServiceCatalogRepository
from signalops.infrastructure.security import Argon2PasswordHasher, JwtAccessTokenCodec
from signalops.infrastructure.settings import get_settings


@lru_cache
def get_redis_client() -> Redis:
    return cast(Redis, Redis.from_url(get_settings().redis_url, decode_responses=True))


def get_health_service() -> HealthService:
    settings = get_settings()
    return HealthService(
        engine=engine,
        redis=get_redis_client(),
        qdrant_url=str(settings.qdrant_url),
        timeout_seconds=settings.dependency_timeout_seconds,
        qdrant_api_key=(
            settings.qdrant_api_key.get_secret_value() if settings.qdrant_api_key else None
        ),
    )


async def close_dependencies() -> None:
    await get_redis_client().aclose()


SessionDependency = Annotated[AsyncSession, Depends(get_session)]
bearer = HTTPBearer(auto_error=False)


def get_authentication_service(session: SessionDependency) -> AuthenticationService:
    settings = get_settings()
    return AuthenticationService(
        SqlAlchemyIdentityRepository(session),
        Argon2PasswordHasher(),
        JwtAccessTokenCodec(settings),
        settings.refresh_token_days,
    )


AuthenticationServiceDependency = Annotated[
    AuthenticationService, Depends(get_authentication_service)
]


async def get_current_principal(
    authentication: AuthenticationServiceDependency,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Principal:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("A bearer access token is required")
    return await authentication.authenticate_access_token(credentials.credentials)


PrincipalDependency = Annotated[Principal, Depends(get_current_principal)]


def get_demo_rate_limiter() -> DemoRateLimiter:
    return DemoRateLimiter(get_redis_client(), get_settings())


DemoRateLimiterDependency = Annotated[DemoRateLimiter, Depends(get_demo_rate_limiter)]


async def limit_incident_mutation(
    principal: PrincipalDependency, limiter: DemoRateLimiterDependency
) -> None:
    await limiter.consume(
        "incident-mutation",
        f"{principal.organization_id}:{principal.user_id}",
        get_settings().rate_limit_mutations,
    )


async def limit_investigation_mutation(
    principal: PrincipalDependency, limiter: DemoRateLimiterDependency
) -> None:
    await limiter.consume(
        "investigation-mutation",
        f"{principal.organization_id}:{principal.user_id}",
        get_settings().rate_limit_mutations,
    )


async def limit_search_request(
    principal: PrincipalDependency, limiter: DemoRateLimiterDependency
) -> None:
    await limiter.consume(
        "search",
        f"{principal.organization_id}:{principal.user_id}",
        get_settings().rate_limit_search,
    )


async def limit_ai_generation(principal: PrincipalDependency) -> None:
    await RedisAIGenerationQuota(get_redis_client(), get_settings()).consume(
        principal.organization_id, principal.user_id
    )


def require_demo_ai_generation_enabled(principal: PrincipalDependency) -> None:
    settings = get_settings()
    if (
        settings.demo_mode
        and principal.email.lower() == settings.demo_user_email.lower()
        and not settings.demo_allow_ai_generation
    ):
        raise AuthorizationError(
            "Live AI generation is disabled for the shared demo account; "
            "accepted briefings remain available"
        )


def get_organization_context(principal: PrincipalDependency) -> UUID:
    return principal.organization_id


OrganizationContextDependency = Annotated[UUID, Depends(get_organization_context)]


def get_service_catalog_service(session: SessionDependency) -> ServiceCatalogService:
    return ServiceCatalogService(SqlAlchemyServiceCatalogRepository(session))


ServiceCatalogDependency = Annotated[ServiceCatalogService, Depends(get_service_catalog_service)]


def get_incident_service(session: SessionDependency) -> IncidentService:
    return IncidentService(SqlAlchemyIncidentRepository(session))


IncidentServiceDependency = Annotated[IncidentService, Depends(get_incident_service)]


def get_investigation_service(session: SessionDependency) -> InvestigationService:
    return InvestigationService(SqlAlchemyInvestigationRepository(session))


InvestigationServiceDependency = Annotated[InvestigationService, Depends(get_investigation_service)]


async def get_ai_service(session: SessionDependency) -> AsyncIterator[AIService]:
    settings = get_settings()
    provider = create_ai_provider(settings, redis=get_redis_client(), max_retries=0)
    try:
        yield AIService(
            SqlAlchemyAIRepository(session), provider, prompt_version=settings.ai_prompt_version
        )
    finally:
        if isinstance(provider, OpenAICompatibleProvider):
            await provider.aclose()


AIServiceDependency = Annotated[AIService, Depends(get_ai_service)]


def get_knowledge_service(session: SessionDependency) -> KnowledgeService:
    return KnowledgeService(SqlAlchemyKnowledgeRepository(session))


KnowledgeServiceDependency = Annotated[KnowledgeService, Depends(get_knowledge_service)]


async def get_search_service(session: SessionDependency) -> AsyncIterator[SearchService]:
    settings = get_settings()
    redis = get_redis_client()
    embeddings = create_embedding_provider(settings, redis=redis, max_retries=0)
    semantic_store = QdrantVectorStore(
        str(settings.qdrant_url),
        embeddings.dimensions,
        settings.dependency_timeout_seconds,
        api_key=settings.qdrant_api_key.get_secret_value() if settings.qdrant_api_key else None,
        embedding_version=embeddings.version,
    )
    semantic_quota = RedisSemanticSearchQuota(redis, settings)
    try:
        yield SearchService(
            SqlAlchemySearchRepository(session),
            embeddings,
            semantic_store,
            semantic_quota=semantic_quota,
        )
    finally:
        await semantic_store.aclose()
        if isinstance(embeddings, OpenAIEmbeddingProvider | GeminiEmbeddingProvider):
            await embeddings.aclose()


SearchServiceDependency = Annotated[SearchService, Depends(get_search_service)]


def get_outbox_service(session: SessionDependency) -> OutboxOperationsService:
    return OutboxOperationsService(SqlAlchemyOutboxRepository(session))


OutboxServiceDependency = Annotated[OutboxOperationsService, Depends(get_outbox_service)]


def get_semantic_operations_service(session: SessionDependency) -> SemanticOperationsService:
    return SemanticOperationsService(SqlAlchemySemanticRepository(session))


SemanticOperationsDependency = Annotated[
    SemanticOperationsService, Depends(get_semantic_operations_service)
]


def require_csrf(request: Request) -> None:
    settings = get_settings()
    header = request.headers.get("X-CSRF-Token")
    cookie = request.cookies.get(settings.csrf_cookie_name)
    if not header or not cookie or not hmac.compare_digest(header, cookie):
        raise CsrfError("The CSRF token is missing or invalid")


CsrfDependency = Annotated[None, Depends(require_csrf)]
