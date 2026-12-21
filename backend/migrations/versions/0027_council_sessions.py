"""Council sessions: periodic round-table of all agents.

Revision ID: 0027_council_sessions
Revises: 0026_monthly_item_extra_domains
Create Date: 2026-12-21

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0027_council_sessions"
down_revision: Union[str, None] = "0026_monthly_item_extra_domains"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "council_sessions",
        sa.Column("id", sa.dialects.postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=300), server_default="", nullable=False),
        sa.Column("summary", sa.Text(), server_default="", nullable=False),
        sa.Column(
            "transcript",
            sa.dialects.postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("viewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_council_sessions_created_at", "council_sessions", ["created_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_council_sessions_created_at", table_name="council_sessions")
    op.drop_table("council_sessions")
