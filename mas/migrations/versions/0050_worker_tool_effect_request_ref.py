"""Persist bounded request refs and mutating classification on tool effects."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0050_worker_tool_effect_request_ref"
down_revision = "0049_worker_evidence_idempotency"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "worker_tool_effects",
        sa.Column("request_json", JSONB()),
    )
    op.add_column(
        "worker_tool_effects",
        sa.Column("side_effect", sa.Boolean(), server_default=sa.text("true")),
    )


def downgrade() -> None:
    op.drop_column("worker_tool_effects", "side_effect")
    op.drop_column("worker_tool_effects", "request_json")
