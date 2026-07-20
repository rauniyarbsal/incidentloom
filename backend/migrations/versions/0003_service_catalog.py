"""Add tenant-scoped teams and services."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_service_catalog"
down_revision: str | None = "0002_identity_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "teams",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("slug", sa.String(63), nullable=False),
        sa.Column("description", sa.Text()),
        *timestamps(),
        sa.UniqueConstraint("organization_id", "slug", name="uq_team_org_slug"),
    )
    op.create_table(
        "services",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owning_team_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("teams.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("slug", sa.String(63), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("tier", sa.String(20), nullable=False),
        sa.Column("lifecycle_status", sa.String(20), nullable=False),
        sa.Column("repository_url", sa.String(2048)),
        sa.Column("runbook_url", sa.String(2048)),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        *timestamps(),
        sa.CheckConstraint(
            "tier IN ('tier_1', 'tier_2', 'tier_3', 'internal')", name="ck_service_tier"
        ),
        sa.CheckConstraint(
            "lifecycle_status IN ('production', 'staging', 'deprecated', 'retired')",
            name="ck_service_lifecycle_status",
        ),
        sa.UniqueConstraint("organization_id", "slug", name="uq_service_org_slug"),
    )
    op.create_index("ix_services_org_team", "services", ["organization_id", "owning_team_id"])
    op.create_index(
        "ix_services_org_tier_status",
        "services",
        ["organization_id", "tier", "lifecycle_status"],
    )


def downgrade() -> None:
    op.drop_table("services")
    op.drop_table("teams")
