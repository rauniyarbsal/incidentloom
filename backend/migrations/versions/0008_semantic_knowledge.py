"""Add semantic projection indexing state."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008_semantic_knowledge"
down_revision: str | None = "0007_transactional_outbox"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "semantic_index_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("entity_type", sa.String(30), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(20), server_default="pending", nullable=False),
        sa.Column("content_hash", sa.String(64)),
        sa.Column("embedding_version", sa.String(120), nullable=False),
        sa.Column("indexed_points", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_indexed_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "entity_type IN ('runbook', 'evidence', 'timeline', 'incident', 'service')",
            name="ck_semantic_entity_type",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'indexing', 'indexed', 'failed')",
            name="ck_semantic_index_status",
        ),
        sa.CheckConstraint("indexed_points >= 0", name="ck_semantic_points_nonnegative"),
        sa.UniqueConstraint(
            "organization_id", "entity_type", "entity_id", name="uq_semantic_record_entity"
        ),
    )
    op.create_index(
        "ix_semantic_records_org_status",
        "semantic_index_records",
        ["organization_id", "status", "updated_at"],
    )
    op.create_index(
        "ix_semantic_records_org_type",
        "semantic_index_records",
        ["organization_id", "entity_type"],
    )


def downgrade() -> None:
    op.drop_table("semantic_index_records")
