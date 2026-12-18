"""Schedule domain: calendar events and agent-managed notes.

Revision ID: 0011_schedule
Revises: 0010_goals
Create Date: 2026-12-18

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0011_schedule"
down_revision: Union[str, None] = "0010_goals"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "schedule_events",
        sa.Column("id", sa.dialects.postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(length=20), server_default="event", nullable=False),
        sa.Column("yearly", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("remind_before_days", sa.Integer(), server_default="7", nullable=False),
        sa.Column("notes", sa.Text(), server_default="", nullable=False),
        sa.Column("domain", sa.String(length=20), nullable=True),
        sa.Column("amount_bam", sa.Numeric(10, 2), nullable=True),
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
            "kind IN ('event', 'birthday', 'deadline', 'appointment', 'reminder')",
            name="ck_schedule_events_kind",
        ),
        sa.CheckConstraint(
            "domain IS NULL OR domain IN ('body', 'goals', 'finances', 'car', 'schedule')",
            name="ck_schedule_events_domain",
        ),
    )
    op.create_index("ix_schedule_events_event_date", "schedule_events", ["event_date"])
    op.create_table(
        "schedule_notes",
        sa.Column("id", sa.dialects.postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("on_date", sa.Date(), nullable=True),
        sa.Column("done", sa.Boolean(), server_default="false", nullable=False),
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
    )
    op.create_index("ix_schedule_notes_on_date", "schedule_notes", ["on_date"])
    op.create_index("ix_schedule_notes_done", "schedule_notes", ["done"])


def downgrade() -> None:
    op.drop_table("schedule_notes")
    op.drop_table("schedule_events")
