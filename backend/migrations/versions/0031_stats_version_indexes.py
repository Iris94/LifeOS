"""Indexes on updated_at for the finances stats data-version probe.

Revision ID: 0031_stats_version_indexes
Revises: 0030_goal_extend_proposal_kind
Create Date: 2026-12-21

"""

from typing import Sequence, Union

from alembic import op

revision: str = "0031_stats_version_indexes"
down_revision: Union[str, None] = "0030_goal_extend_proposal_kind"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "ix_transactions_updated_at", "transactions", ["updated_at"], unique=False
    )
    op.create_index(
        "ix_finance_monthly_items_updated_at",
        "finance_monthly_items",
        ["updated_at"],
        unique=False,
    )
    op.create_index("ix_goals_updated_at", "goals", ["updated_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_goals_updated_at", table_name="goals")
    op.drop_index("ix_finance_monthly_items_updated_at", table_name="finance_monthly_items")
    op.drop_index("ix_transactions_updated_at", table_name="transactions")
