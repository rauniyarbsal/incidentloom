"""Enforce single active AI generation per incident."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_ai_active_generation_guard"
down_revision: str | None = "0009_ai_briefings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "uq_ai_generations_active_incident",
        "ai_generations",
        ["organization_id", "incident_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )


def downgrade() -> None:
    op.drop_index("uq_ai_generations_active_incident", table_name="ai_generations")
