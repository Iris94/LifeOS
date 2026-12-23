"""Finance items that repeat once a year.

Existing items stay monthly. The server default keeps older code, which
does not know the column, able to insert.

Revision ID: 0032_finance_yearly_cadence
Revises: 0031_stats_version_indexes
Create Date: 2026-12-23

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0032_finance_yearly_cadence"
down_revision: Union[str, None] = "0031_stats_version_indexes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "finance_monthly_items",
        sa.Column("cadence", sa.String(length=10), server_default="monthly", nullable=False),
    )
    op.create_check_constraint(
        "ck_finance_monthly_items_cadence",
        "finance_monthly_items",
        "cadence IN ('monthly', 'yearly')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_finance_monthly_items_cadence", "finance_monthly_items", type_="check"
    )
    op.drop_column("finance_monthly_items", "cadence")
