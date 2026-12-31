"""Add durable bounded delivery/QA correction cycles."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0051_delivery_cycles"
down_revision = "0050_worker_tool_effect_request_ref"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "delivery_cycles",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("company_id", sa.UUID()),
        sa.Column("deliverable_name", sa.Text()),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("requirements", JSONB(), server_default="[]", nullable=False),
        sa.Column("status", sa.Text(), server_default="PENDING", nullable=False),
        sa.Column("cycle_number", sa.Integer(), server_default="1", nullable=False),
        sa.Column("max_cycles", sa.Integer(), server_default="3", nullable=False),
        sa.Column("max_cost_usd", sa.Double()),
        sa.Column("cost_usd", sa.Double(), server_default="0", nullable=False),
        sa.Column("implementation_worker_id", sa.UUID()),
        sa.Column("review_worker_id", sa.UUID()),
        sa.Column("current_implementation_run_id", sa.UUID()),
        sa.Column("current_review_run_id", sa.UUID()),
        sa.Column("last_accepted_run_id", sa.UUID()),
        sa.Column("last_review_run_id", sa.UUID()),
        sa.Column("seed_from_run_id", sa.UUID()),
        sa.Column("artifact_revision", JSONB(), server_default="{}", nullable=False),
        sa.Column("qa_review", JSONB(), server_default="{}", nullable=False),
        sa.Column("findings", JSONB(), server_default="[]", nullable=False),
        sa.Column("verification", JSONB(), server_default="{}", nullable=False),
        sa.Column("correction_history", JSONB(), server_default="[]", nullable=False),
        sa.Column("escalation_reason", sa.Text()),
        sa.Column("created_by", sa.Text()),
        sa.Column("idempotency_key", sa.Text(), nullable=False),
        sa.Column("started_at", sa.TIMESTAMP(timezone=True)),
        sa.Column("completed_at", sa.TIMESTAMP(timezone=True)),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "project_id",
            "idempotency_key",
            name="uq_delivery_cycle_project_idempotency",
        ),
        sa.CheckConstraint(
            "status IN ('PENDING', 'IMPLEMENTING', 'REVIEWING', 'ACCEPTED', "
            "'ESCALATED', 'CANCELLED', 'FAILED')",
            name="ck_delivery_cycle_status",
        ),
        sa.CheckConstraint("max_cycles >= 1", name="ck_delivery_cycle_max_cycles"),
        sa.CheckConstraint("cycle_number >= 1", name="ck_delivery_cycle_number"),
    )
    op.create_index(
        "ix_delivery_cycles_project_status",
        "delivery_cycles",
        ["project_id", "status"],
    )
    op.create_index(
        "ix_delivery_cycles_active",
        "delivery_cycles",
        ["status", "updated_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_delivery_cycles_active", table_name="delivery_cycles")
    op.drop_index("ix_delivery_cycles_project_status", table_name="delivery_cycles")
    op.drop_table("delivery_cycles")
