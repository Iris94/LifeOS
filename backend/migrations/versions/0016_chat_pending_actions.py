"""Pending chat actions awaiting user confirmation (or auto-applied, undoable).

Revision ID: 0016_chat_pending_actions
Revises: 0015_goal_optional_date
Create Date: 2026-12-19

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0016_chat_pending_actions"
down_revision: Union[str, None] = "0015_goal_optional_date"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "chat_pending_actions",
        sa.Column("id", sa.dialects.postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("conversation_id", sa.dialects.postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("agent_slug", sa.String(length=100), nullable=False),
        sa.Column("domain", sa.String(length=50), nullable=True),
        sa.Column("kind", sa.String(length=64), nullable=False, server_default="chat_action"),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False, server_default=""),
        sa.Column("payload", sa.dialects.postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column(
            "run_id",
            sa.dialects.postgresql.UUID(as_uuid=True),
            sa.ForeignKey("agent_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "applied_resource_ids",
            sa.dialects.postgresql.JSONB,
            nullable=False,
            server_default="[]",
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'applied', 'applied_auto', 'dismissed', 'undone', 'failed')",
            name="ck_chat_pending_actions_status",
        ),
    )
    op.create_index(
        "ix_chat_pending_actions_conversation_id",
        "chat_pending_actions",
        ["conversation_id"],
    )
    op.create_index(
        "ix_chat_pending_actions_agent_slug", "chat_pending_actions", ["agent_slug"]
    )
    op.create_index("ix_chat_pending_actions_status", "chat_pending_actions", ["status"])


def downgrade() -> None:
    op.drop_table("chat_pending_actions")
