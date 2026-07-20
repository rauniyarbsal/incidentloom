from __future__ import annotations

import asyncio
from collections import Counter

import structlog
from sqlalchemy import func, select

from signalops.infrastructure.database.models import (
    EvidenceItemModel,
    IncidentArtifactModel,
    IncidentModel,
    IncidentRelatedLinkModel,
    IncidentServiceModel,
    MembershipModel,
    OrganizationModel,
    RunbookModel,
    SemanticIndexRecordModel,
    TimelineEventModel,
    UserModel,
)
from signalops.infrastructure.database.session import close_database, session_factory
from signalops.infrastructure.logging import configure_logging
from signalops.infrastructure.settings import get_settings

PRIMARY_TITLE = "Checkout API elevated error rate after gateway policy deployment"


async def verify() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    async with session_factory() as session:
        organization_slug = "incidentloom-demo" if settings.demo_mode else "incidentloom-local"
        organization = await session.scalar(
            select(OrganizationModel).where(OrganizationModel.slug == organization_slug)
        )
        if not organization:
            raise RuntimeError("Canonical IncidentLoom demo organization is missing")
        incident = await session.scalar(
            select(IncidentModel).where(
                IncidentModel.organization_id == organization.id,
                IncidentModel.title == PRIMARY_TITLE,
            )
        )
        if not incident:
            raise RuntimeError("Primary demo incident is missing")

        service_count = await session.scalar(
            select(func.count())
            .select_from(IncidentServiceModel)
            .where(IncidentServiceModel.incident_id == incident.id)
        )
        timeline_kinds = list(
            await session.scalars(
                select(TimelineEventModel.kind).where(
                    TimelineEventModel.organization_id == organization.id,
                    TimelineEventModel.incident_id == incident.id,
                )
            )
        )
        evidence_types = list(
            await session.scalars(
                select(EvidenceItemModel.source_type).where(
                    EvidenceItemModel.organization_id == organization.id,
                    EvidenceItemModel.incident_id == incident.id,
                )
            )
        )
        runbook_count = await session.scalar(
            select(func.count())
            .select_from(RunbookModel)
            .where(
                RunbookModel.organization_id == organization.id,
                RunbookModel.slug == "checkout-gateway-policy-rollback",
                RunbookModel.status == "published",
            )
        )
        related_count = await session.scalar(
            select(func.count())
            .select_from(IncidentRelatedLinkModel)
            .where(
                IncidentRelatedLinkModel.organization_id == organization.id,
                IncidentRelatedLinkModel.source_incident_id == incident.id,
            )
        )
        artifact_count = await session.scalar(
            select(func.count())
            .select_from(IncidentArtifactModel)
            .where(
                IncidentArtifactModel.organization_id == organization.id,
                IncidentArtifactModel.incident_id == incident.id,
            )
        )
        semantic_count = await session.scalar(
            select(func.count())
            .select_from(SemanticIndexRecordModel)
            .where(SemanticIndexRecordModel.organization_id == organization.id)
        )
        demo_role = None
        if settings.demo_mode:
            demo_role = await session.scalar(
                select(MembershipModel.role)
                .join(UserModel, UserModel.id == MembershipModel.user_id)
                .where(
                    MembershipModel.organization_id == organization.id,
                    UserModel.email == settings.demo_user_email,
                )
            )

        checks = {
            "affected_services": int(service_count or 0) >= 2,
            "status_history": timeline_kinds.count("status_change") >= 3,
            "investigation_note": "note" in timeline_kinds,
            "decision": "decision" in timeline_kinds,
            "deployment_evidence": "deploy" in evidence_types,
            "log_evidence": "log" in evidence_types,
            "alert_evidence": "alert" in evidence_types,
            "published_runbook": int(runbook_count or 0) == 1,
            "related_incident": int(related_count or 0) >= 1,
            "accepted_canonical_artifact": int(artifact_count or 0) == 1,
            "semantic_projection_records": int(semantic_count or 0) > 0,
            "restricted_demo_responder": not settings.demo_mode or demo_role == "responder",
        }
        failed = [name for name, passed in checks.items() if not passed]
        if failed:
            raise RuntimeError(f"Demo verification failed: {', '.join(failed)}")
        structlog.get_logger().info(
            "demo_verified",
            incident_id=str(incident.id),
            checks=Counter({"passed": len(checks), "failed": 0}),
        )


async def main() -> None:
    try:
        await verify()
    finally:
        await close_database()


if __name__ == "__main__":
    asyncio.run(main())
