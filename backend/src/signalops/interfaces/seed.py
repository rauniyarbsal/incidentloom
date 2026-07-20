from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import structlog
from sqlalchemy import select

from signalops.domain.identity import Role
from signalops.domain.incident import IncidentStatus, Severity
from signalops.domain.investigation import EvidenceSourceType, TimelineEventKind
from signalops.domain.knowledge import RelationshipType, RunbookStatus
from signalops.domain.service_catalog import LifecycleStatus, ServiceTier
from signalops.infrastructure.database.models import (
    AICitationModel,
    AIGenerationModel,
    EvidenceItemModel,
    IncidentArtifactModel,
    IncidentModel,
    IncidentRelatedLinkModel,
    IncidentServiceModel,
    MembershipModel,
    OrganizationModel,
    RunbookModel,
    ServiceModel,
    TeamModel,
    TimelineEventModel,
    UserModel,
)
from signalops.infrastructure.database.session import close_database, session_factory
from signalops.infrastructure.logging import configure_logging
from signalops.infrastructure.security import Argon2PasswordHasher
from signalops.infrastructure.settings import get_settings

SEED_EMAIL = "admin@incidentloom.local"
SEED_PASSWORD = "ChangeMe123!"
DEMO_EMAIL = "demo@incidentloom.app"
CANONICAL_ARTIFACT_TITLE = "Accepted investigation briefing · Checkout gateway regression"


async def seed() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = structlog.get_logger()
    if not settings.demo_mode and settings.environment != "development":
        raise RuntimeError("The local administrator seed is restricted to development")
    seed_email = settings.demo_user_email if settings.demo_mode else SEED_EMAIL
    seed_password = (
        settings.demo_user_password.get_secret_value()
        if settings.demo_mode and settings.demo_user_password
        else SEED_PASSWORD
    )
    if settings.demo_mode and not settings.demo_user_password:
        raise RuntimeError("SIGNALOPS_DEMO_USER_PASSWORD is required in demo mode")
    seed_role = Role.RESPONDER if settings.demo_mode else Role.ADMIN
    organization_slug = "incidentloom-demo" if settings.demo_mode else "incidentloom-local"
    organization_name = (
        "IncidentLoom Demo Workspace" if settings.demo_mode else "IncidentLoom Local"
    )
    async with session_factory() as session:
        existing = await session.scalar(select(UserModel).where(UserModel.email == seed_email))
        if existing is None:
            organization = OrganizationModel(
                id=uuid4(), slug=organization_slug, name=organization_name
            )
            user = UserModel(
                id=uuid4(),
                email=seed_email,
                display_name="Demo Responder" if settings.demo_mode else "Local Administrator",
                password_hash=Argon2PasswordHasher().hash(seed_password),
                is_active=True,
            )
            membership = MembershipModel(
                id=uuid4(), organization=organization, user=user, role=seed_role.value
            )
            session.add_all([organization, user, membership])
            await session.flush()
            existing = user
            logger.info("seed_user_created", email=seed_email, role=seed_role.value)
        else:
            existing_organization = await session.scalar(
                select(OrganizationModel)
                .join(MembershipModel, MembershipModel.organization_id == OrganizationModel.id)
                .where(MembershipModel.user_id == existing.id)
            )
            if existing_organization is None:
                if not settings.demo_mode:
                    raise RuntimeError("Seed user has no organization membership")
                organization = OrganizationModel(
                    id=uuid4(), slug=organization_slug, name=organization_name
                )
                session.add_all(
                    [
                        organization,
                        MembershipModel(
                            id=uuid4(),
                            organization=organization,
                            user=existing,
                            role=Role.RESPONDER.value,
                        ),
                    ]
                )
                await session.flush()
            else:
                organization = existing_organization
            if settings.demo_mode:
                existing.password_hash = Argon2PasswordHasher().hash(seed_password)
                existing.display_name = "Demo Responder"
                existing.is_active = True
                memberships = (
                    await session.scalars(
                        select(MembershipModel).where(MembershipModel.user_id == existing.id)
                    )
                ).all()
                for item in memberships:
                    item.role = Role.RESPONDER.value
            logger.info("seed_user_exists", email=seed_email, role=seed_role.value)

        team_specs = [
            (
                "platform-engineering",
                "Platform Engineering",
                "Core runtime and reliability systems.",
            ),
            (
                "product-foundations",
                "Product Foundations",
                "Customer-facing platform capabilities.",
            ),
        ]
        teams: dict[str, TeamModel] = {}
        for slug, name, description in team_specs:
            team = await session.scalar(
                select(TeamModel).where(
                    TeamModel.organization_id == organization.id, TeamModel.slug == slug
                )
            )
            if team is None:
                team = TeamModel(
                    id=uuid4(),
                    organization_id=organization.id,
                    slug=slug,
                    name=name,
                    description=description,
                )
                session.add(team)
                await session.flush()
            teams[slug] = team

        service_specs = [
            (
                "checkout-api",
                "Checkout API",
                "Checkout orchestration, pricing validation, and order submission.",
                "product-foundations",
                ServiceTier.TIER_1,
                LifecycleStatus.PRODUCTION,
                "https://github.com/example/checkout-api",
                "https://runbooks.example.local/checkout-api",
            ),
            (
                "api-gateway",
                "API Gateway",
                "Public traffic routing and policy enforcement.",
                "platform-engineering",
                ServiceTier.TIER_1,
                LifecycleStatus.PRODUCTION,
                "https://github.com/example/api-gateway",
                "https://runbooks.example.local/api-gateway",
            ),
            (
                "identity-service",
                "Identity Service",
                "Authentication and organization access control.",
                "platform-engineering",
                ServiceTier.TIER_1,
                LifecycleStatus.PRODUCTION,
                "https://github.com/example/identity-service",
                "https://runbooks.example.local/identity-service",
            ),
            (
                "notification-worker",
                "Notification Worker",
                "Asynchronous delivery of operational notifications.",
                "product-foundations",
                ServiceTier.TIER_2,
                LifecycleStatus.PRODUCTION,
                "https://github.com/example/notification-worker",
                "https://runbooks.example.local/notification-worker",
            ),
            (
                "developer-portal",
                "Developer Portal",
                "Internal service discovery and engineering workflows.",
                "product-foundations",
                ServiceTier.INTERNAL,
                LifecycleStatus.STAGING,
                "https://github.com/example/developer-portal",
                None,
            ),
        ]
        created_services = 0
        services: dict[str, ServiceModel] = {}
        for (
            slug,
            name,
            description,
            team_slug,
            tier,
            lifecycle,
            repository,
            runbook,
        ) in service_specs:
            existing_service = await session.scalar(
                select(ServiceModel).where(
                    ServiceModel.organization_id == organization.id, ServiceModel.slug == slug
                )
            )
            if existing_service is None:
                existing_service = ServiceModel(
                    id=uuid4(),
                    organization_id=organization.id,
                    owning_team_id=teams[team_slug].id,
                    slug=slug,
                    name=name,
                    description=description,
                    tier=tier.value,
                    lifecycle_status=lifecycle.value,
                    repository_url=repository,
                    runbook_url=runbook,
                    version=1,
                )
                session.add(existing_service)
                await session.flush()
                created_services += 1
            services[slug] = existing_service

        now = datetime.now(UTC)
        incident_specs = [
            (
                1,
                "Checkout API elevated error rate after gateway policy deployment",
                Severity.SEV2,
                IncidentStatus.INVESTIGATING,
                "Checkout attempts intermittently returned 502 responses after a gateway "
                "policy deployment; payment data remained intact.",
                ["checkout-api", "api-gateway"],
                95,
            ),
            (
                2,
                "Notification delivery backlog",
                Severity.SEV3,
                IncidentStatus.MITIGATED,
                "Customer notifications were delayed while workers recovered.",
                ["notification-worker"],
                310,
            ),
            (
                3,
                "Checkout authentication timeouts during gateway rollout",
                Severity.SEV4,
                IncidentStatus.RESOLVED,
                "A previous gateway policy caused checkout authentication timeouts until "
                "the policy was rolled back.",
                ["checkout-api", "api-gateway", "identity-service"],
                1440,
            ),
        ]
        created_incidents = 0
        incidents: dict[int, IncidentModel] = {}
        for number, title, severity, status, impact, service_slugs, minutes_ago in incident_specs:
            incident = await session.scalar(
                select(IncidentModel).where(
                    IncidentModel.organization_id == organization.id, IncidentModel.number == number
                )
            )
            if incident is None:
                started_at = now - timedelta(minutes=minutes_ago)
                incident = IncidentModel(
                    id=uuid4(),
                    organization_id=organization.id,
                    number=number,
                    title=title,
                    description=impact,
                    severity=severity.value,
                    status=status.value,
                    impact=impact,
                    commander_user_id=existing.id,
                    started_at=started_at,
                    detected_at=started_at + timedelta(minutes=4),
                    mitigated_at=now - timedelta(minutes=20)
                    if status in {IncidentStatus.MITIGATED, IncidentStatus.RESOLVED}
                    else None,
                    resolved_at=now - timedelta(minutes=5)
                    if status == IncidentStatus.RESOLVED
                    else None,
                    closed_at=None,
                    created_by_user_id=existing.id,
                    version=1,
                )
                session.add(incident)
                await session.flush()
                session.add_all(
                    [
                        IncidentServiceModel(
                            incident_id=incident.id,
                            service_id=services[slug].id,
                            organization_id=organization.id,
                            impact=impact,
                        )
                        for slug in service_slugs
                    ]
                )
                created_incidents += 1
            else:
                incident.description = impact
                incident.impact = impact
            incidents[number] = incident

        timeline_specs = [
            (
                1,
                TimelineEventKind.STATUS_CHANGE,
                "Incident triggered after checkout 5xx alerts crossed the response threshold.",
                94,
            ),
            (
                1,
                TimelineEventKind.STATUS_CHANGE,
                "Incident acknowledged by the platform responder.",
                91,
            ),
            (
                1,
                TimelineEventKind.NOTE,
                "Checkout failures correlate with gateway policy version 2026.07.16.4; "
                "payment authorization remains healthy.",
                88,
            ),
            (
                1,
                TimelineEventKind.DECISION,
                "Paused gateway deployments and prepared a controlled policy rollback while "
                "the checkout team validates recovery criteria.",
                74,
            ),
            (
                1,
                TimelineEventKind.STATUS_CHANGE,
                "Investigation started with Checkout API and API Gateway owners.",
                87,
            ),
            (
                2,
                TimelineEventKind.NOTE,
                "Worker concurrency was increased to drain the delivery backlog.",
                270,
            ),
            (
                3,
                TimelineEventKind.DECISION,
                "Rolled back the gateway authentication policy to the previous stable version.",
                1410,
            ),
            (
                3,
                TimelineEventKind.NOTE,
                "Rollback completed and checkout authentication recovered without further "
                "timeout errors.",
                1395,
            ),
        ]
        created_timeline = 0
        for incident_number, kind, message, minutes_ago in timeline_specs:
            incident = incidents[incident_number]
            found = await session.scalar(
                select(TimelineEventModel.id).where(
                    TimelineEventModel.organization_id == organization.id,
                    TimelineEventModel.incident_id == incident.id,
                    TimelineEventModel.message == message,
                )
            )
            if found is None:
                session.add(
                    TimelineEventModel(
                        id=uuid4(),
                        organization_id=organization.id,
                        incident_id=incident.id,
                        kind=kind.value,
                        message=message,
                        occurred_at=now - timedelta(minutes=minutes_ago),
                        actor_user_id=existing.id,
                        event_metadata={"seeded": True},
                    )
                )
                created_timeline += 1

        evidence_specs = [
            (
                1,
                "Checkout upstream timeout sample",
                EvidenceSourceType.LOG,
                "Gateway logs show checkout upstream_response_timeout after 1.5 seconds while "
                "the same requests reach a healthy checkout replica directly.",
                "checkout-api",
                84,
            ),
            (
                1,
                "Gateway policy deployment 2026.07.16.4",
                EvidenceSourceType.DEPLOY,
                "Gateway policy 2026.07.16.4 enabled stricter authentication forwarding seven "
                "minutes before checkout errors increased.",
                "api-gateway",
                102,
            ),
            (
                1,
                "Checkout elevated error-rate alert",
                EvidenceSourceType.ALERT,
                "Checkout 5xx rate exceeded 8% for ten minutes; the alert links the change "
                "window to the gateway policy rollout.",
                "checkout-api",
                93,
            ),
            (
                2,
                "Queue depth snapshot",
                EvidenceSourceType.METRIC,
                "Notification queue peaked at 84,200 pending deliveries.",
                "notification-worker",
                295,
            ),
            (
                3,
                "Historical rollback evidence",
                EvidenceSourceType.RUNBOOK,
                "A controlled gateway policy rollback restored checkout authentication.",
                "api-gateway",
                1400,
            ),
        ]
        created_evidence = 0
        for (
            incident_number,
            title,
            source_type,
            content,
            service_slug,
            minutes_ago,
        ) in evidence_specs:
            incident = incidents[incident_number]
            evidence_found = await session.scalar(
                select(EvidenceItemModel).where(
                    EvidenceItemModel.organization_id == organization.id,
                    EvidenceItemModel.incident_id == incident.id,
                    EvidenceItemModel.title == title,
                )
            )
            if evidence_found is None:
                session.add(
                    EvidenceItemModel(
                        id=uuid4(),
                        organization_id=organization.id,
                        incident_id=incident.id,
                        service_id=services[service_slug].id,
                        source_type=source_type.value,
                        title=title,
                        content=content,
                        external_url=None,
                        occurred_at=now - timedelta(minutes=minutes_ago),
                        evidence_metadata={"seeded": True},
                        created_by_user_id=existing.id,
                    )
                )
                created_evidence += 1
            else:
                evidence_found.content = content

        runbook_specs = [
            (
                "checkout-gateway-policy-rollback",
                "Checkout Gateway Policy Rollback",
                "Validate and safely roll back gateway policy changes affecting checkout.",
                "checkout-api",
                RunbookStatus.PUBLISHED,
                "## Confirm correlation\nCompare checkout failures with the gateway change "
                "window and validate direct checkout health.\n\n## Roll back\nPause policy "
                "deployments, restore the last verified policy, and have a human responder "
                "confirm checkout recovery.\n\n## Preserve evidence\nRecord the policy version, "
                "log samples, decision, and recovery validation in the incident workspace.",
            ),
            (
                "api-gateway-5xx-response",
                "API Gateway 5xx Response",
                "Triage elevated gateway error rates and isolate upstream failures.",
                "api-gateway",
                RunbookStatus.PUBLISHED,
                "## Confirm impact\nValidate affected routes and error distribution.\n\n"
                "## Investigate\nCompare the latest gateway policy and upstream health.\n\n"
                "## Mitigate\nPause deployments and perform a controlled rollback of the last "
                "policy change when correlated.",
            ),
            (
                "identity-authentication-failures",
                "Identity Authentication Failures",
                "Restore authentication when token issuance or validation degrades.",
                "identity-service",
                RunbookStatus.PUBLISHED,
                "## Scope\nCheck token issuance, signing-key availability, and dependency "
                "latency.\n\n"
                "## Mitigate\nFail over healthy replicas and validate a test login.",
            ),
            (
                "notification-backlog-recovery",
                "Notification Backlog Recovery",
                "Safely drain delayed notification queues without overwhelming providers.",
                "notification-worker",
                RunbookStatus.PUBLISHED,
                "## Assess\nRecord queue depth and oldest message age.\n\n"
                "## Recover\nIncrease workers gradually and monitor provider rejection rates.",
            ),
            (
                "portal-release-rollback",
                "Developer Portal Release Rollback",
                "Draft procedure for reversing a broken portal deployment.",
                "developer-portal",
                RunbookStatus.DRAFT,
                "## Rollback\nSelect the last verified image and deploy it to staging "
                "before production.",
            ),
        ]
        created_runbooks = 0
        for slug, title, summary, service_slug, runbook_status, body in runbook_specs:
            runbook_found = await session.scalar(
                select(RunbookModel).where(
                    RunbookModel.organization_id == organization.id, RunbookModel.slug == slug
                )
            )
            if runbook_found is None:
                session.add(
                    RunbookModel(
                        id=uuid4(),
                        organization_id=organization.id,
                        service_id=services[service_slug].id,
                        title=title,
                        slug=slug,
                        summary=summary,
                        body=body,
                        version=1,
                        status=runbook_status.value,
                        created_by_user_id=existing.id,
                    )
                )
                created_runbooks += 1
            else:
                runbook_found.title = title
                runbook_found.summary = summary
                runbook_found.body = body
                runbook_found.status = runbook_status.value

        related_specs = [
            (
                1,
                3,
                RelationshipType.REGRESSION,
                "The historical incident involved the same checkout authentication path and "
                "was mitigated by a gateway policy rollback.",
            ),
            (
                2,
                3,
                RelationshipType.SIMILAR,
                "Both investigations required bounded recovery and explicit validation.",
            ),
        ]
        created_related = 0
        for source_number, related_number, relationship_type, note in related_specs:
            found = await session.scalar(
                select(IncidentRelatedLinkModel.id).where(
                    IncidentRelatedLinkModel.organization_id == organization.id,
                    IncidentRelatedLinkModel.source_incident_id == incidents[source_number].id,
                    IncidentRelatedLinkModel.related_incident_id == incidents[related_number].id,
                    IncidentRelatedLinkModel.relationship_type == relationship_type.value,
                )
            )
            if found is None:
                session.add(
                    IncidentRelatedLinkModel(
                        id=uuid4(),
                        organization_id=organization.id,
                        source_incident_id=incidents[source_number].id,
                        related_incident_id=incidents[related_number].id,
                        relationship_type=relationship_type.value,
                        note=note,
                        created_by_user_id=existing.id,
                    )
                )
                created_related += 1

        artifact = await session.scalar(
            select(IncidentArtifactModel).where(
                IncidentArtifactModel.organization_id == organization.id,
                IncidentArtifactModel.incident_id == incidents[1].id,
                IncidentArtifactModel.title == CANONICAL_ARTIFACT_TITLE,
            )
        )
        artifact_created = False
        if artifact is None:
            primary_evidence = await session.scalar(
                select(EvidenceItemModel).where(
                    EvidenceItemModel.organization_id == organization.id,
                    EvidenceItemModel.incident_id == incidents[1].id,
                    EvidenceItemModel.title == "Gateway policy deployment 2026.07.16.4",
                )
            )
            primary_runbook = await session.scalar(
                select(RunbookModel).where(
                    RunbookModel.organization_id == organization.id,
                    RunbookModel.slug == "checkout-gateway-policy-rollback",
                )
            )
            if not primary_evidence or not primary_runbook:
                raise RuntimeError("Canonical cited sources are missing")
            briefing_content = {
                "executiveSummary": (
                    "Checkout errors increased after a gateway policy rollout. Responders "
                    "paused deployments and prepared a controlled rollback while validating "
                    "direct service health."
                ),
                "technicalSummary": (
                    "Evidence links upstream timeouts to gateway policy 2026.07.16.4 while "
                    "direct Checkout API requests remained healthy."
                ),
                "currentStatus": "Investigating with rollback controls prepared.",
                "likelyContributingFactors": [
                    "Gateway authentication-forwarding policy regression"
                ],
                "timelineHighlights": [
                    "Errors crossed the response threshold",
                    "Gateway deployments paused",
                ],
                "evidenceSummary": ["Deployment timing correlates with the error increase"],
                "relevantRunbooks": ["Checkout Gateway Policy Rollback"],
                "relatedIncidents": ["INC-3 documents recovery after a similar rollback"],
                "openQuestions": ["Confirm recovery across every checkout route"],
                "suggestedNextSteps": ["Execute the controlled rollback after human approval"],
                "citations": [
                    {
                        "label": "Gateway policy deployment 2026.07.16.4",
                        "entityUrl": f"/incidents/{incidents[1].id}#evidence",
                    },
                    {
                        "label": "Checkout Gateway Policy Rollback",
                        "entityUrl": f"/runbooks/{primary_runbook.id}",
                    },
                ],
            }
            generation = AIGenerationModel(
                id=uuid4(),
                organization_id=organization.id,
                incident_id=incidents[1].id,
                requested_by_user_id=existing.id,
                kind="incident_briefing",
                status="completed",
                prompt_version=settings.ai_prompt_version,
                provider="canonical-seed",
                model="synthetic-briefing-v1",
                input_token_count=0,
                output_token_count=0,
                latency_ms=0,
                draft_content=briefing_content,
                warnings=["Synthetic portfolio artifact; human acceptance is required."],
                completed_at=now,
            )
            session.add(generation)
            await session.flush()
            session.add_all(
                [
                    AICitationModel(
                        id=uuid4(),
                        organization_id=organization.id,
                        generation_id=generation.id,
                        source_type="evidence",
                        source_id=primary_evidence.id,
                        citation_label=primary_evidence.title,
                        excerpt=primary_evidence.content[:700],
                        relevance_score=1.0,
                    ),
                    AICitationModel(
                        id=uuid4(),
                        organization_id=organization.id,
                        generation_id=generation.id,
                        source_type="runbook",
                        source_id=primary_runbook.id,
                        citation_label=primary_runbook.title,
                        excerpt=primary_runbook.summary[:700],
                        relevance_score=0.95,
                    ),
                    IncidentArtifactModel(
                        id=uuid4(),
                        organization_id=organization.id,
                        incident_id=incidents[1].id,
                        artifact_type="ai_briefing",
                        title=CANONICAL_ARTIFACT_TITLE,
                        content=briefing_content,
                        accepted_generation_id=generation.id,
                        accepted_by_user_id=existing.id,
                        version=1,
                    ),
                ]
            )
            artifact_created = True
        await session.commit()
        logger.info(
            "seed_complete",
            teams=len(teams),
            services_created=created_services,
            incidents_created=created_incidents,
            timeline_created=created_timeline,
            evidence_created=created_evidence,
            runbooks_created=created_runbooks,
            related_links_created=created_related,
            accepted_artifact_created=artifact_created,
        )


async def main() -> None:
    try:
        await seed()
    finally:
        await close_database()


if __name__ == "__main__":
    asyncio.run(main())
