"""Goals domain: goal cards with deadlines and optional money targets.

Revision ID: 0010_goals
Revises: 0009_car
Create Date: 2026-12-18

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0010_goals"
down_revision: Union[str, None] = "0009_car"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "goals",
        sa.Column("id", sa.dialects.postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("text", sa.Text(), server_default="", nullable=False),
        sa.Column("domain", sa.String(length=20), nullable=True),
        sa.Column("target_date", sa.Date(), nullable=False),
        sa.Column("target_amount_bam", sa.Numeric(10, 2), nullable=True),
        sa.Column("monthly_saving_bam", sa.Numeric(10, 2), nullable=True),
        sa.Column("finance_note", sa.Text(), server_default="", nullable=False),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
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
            "status IN ('active', 'extended', 'completed', 'failed')",
            name="ck_goals_status",
        ),
        sa.CheckConstraint(
            "domain IS NULL OR domain IN ('body', 'goals', 'finances', 'car')",
            name="ck_goals_domain",
        ),
        sa.CheckConstraint(
            "target_amount_bam IS NULL OR target_amount_bam > 0",
            name="ck_goals_target_amount",
        ),
    )
    op.create_index("ix_goals_status", "goals", ["status"])


def downgrade() -> None:
    op.drop_table("goals")
