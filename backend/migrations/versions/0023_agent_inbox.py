"""Agent inbox: latest unconsumed facts per domain for live chat context.

Revision ID: 0023_agent_inbox
Revises: 0022_playbook_amendment_kind
Create Date: 2026-12-21

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0023_agent_inbox"
down_revision: Union[str, None] = "0022_playbook_amendment_kind"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agent_inbox",
        sa.Column("id", sa.dialects.postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("domain", sa.String(length=50), nullable=False),
        sa.Column("origin_domain", sa.String(length=50), nullable=True),
        sa.Column("source_table", sa.String(length=80), nullable=False),
        sa.Column("source_id", sa.String(length=80), nullable=False),
        sa.Column("kind", sa.String(length=50), nullable=False),
        sa.Column(
            "payload",
            sa.dialects.postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "domain", "source_table", "source_id", "kind",
            name="uq_agent_inbox_source",
        ),
    )
    op.create_index(
        "ix_agent_inbox_domain", "agent_inbox", ["domain"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_agent_inbox_domain", table_name="agent_inbox")
    op.drop_table("agent_inbox")
