"""Drop finance domain links: domains read rows by their domain tag.

Revision ID: 0017_drop_finance_links
Revises: 0016_chat_pending_actions
Create Date: 2026-12-19

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0017_drop_finance_links"
down_revision: Union[str, None] = "0016_chat_pending_actions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_table("finance_domain_links")


def downgrade() -> None:
    op.create_table(
        "finance_domain_links",
        sa.Column("domain", sa.String(length=20), primary_key=True),
        sa.Column("connected", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.CheckConstraint(
            "domain IN ('body', 'goals', 'car', 'schedule')",
            name="ck_finance_domain_links_domain",
        ),
    )
