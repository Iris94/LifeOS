"""Preserve extra_domains visibility on generated monthly rows.

Revision ID: 0026_monthly_item_extra_domains
Revises: 0025_proposal_kinds_uniform
Create Date: 2026-12-21

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0026_monthly_item_extra_domains"
down_revision: Union[str, None] = "0025_proposal_kinds_uniform"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "finance_monthly_items",
        sa.Column(
            "extra_domains",
            sa.ARRAY(sa.String(length=20)),
            server_default="{}",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("finance_monthly_items", "extra_domains")
