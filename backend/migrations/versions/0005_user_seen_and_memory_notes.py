"""User-seen markers for reports/proposals and structured memory notes.

Revision ID: 0005_user_seen_and_memory_notes
Revises: 0004_jobs_documents_proposals
Create Date: 2026-12-17

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0005_user_seen_and_memory_notes"
down_revision: Union[str, None] = "0004_jobs_documents_proposals"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "agent_reports", sa.Column("user_seen_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "agent_proposals", sa.Column("user_seen_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_table(
        "memory_notes",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("source_run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("confidence", sa.Integer(), nullable=True),
        sa.Column("expires_at", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('fact', 'preference', 'date', 'commitment', 'decision', 'open_loop')",
            name="ck_memory_notes_kind",
        ),
        sa.ForeignKeyConstraint(["source_run_id"], ["agent_runs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_memory_notes_kind", "memory_notes", ["kind"])
    op.create_index("ix_memory_notes_expires_at", "memory_notes", ["expires_at"])


def downgrade() -> None:
    op.drop_table("memory_notes")
    op.drop_column("agent_proposals", "user_seen_at")
    op.drop_column("agent_reports", "user_seen_at")
