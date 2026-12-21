"""Multi-domain visibility tags on finance transactions.

``extra_domains`` is the array of additional domains that can see the
row (Connected services cards, job facts, agent inbox). The primary
``domain`` column stays the owner for counting/grouping.

Revision ID: 0024_extra_domains
Revises: 0023_agent_inbox
Create Date: 2026-12-21

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0024_extra_domains"
down_revision: Union[str, None] = "0023_agent_inbox"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "transactions",
        sa.Column(
            "extra_domains",
            sa.ARRAY(sa.String(length=20)),
            server_default="{}",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("transactions", "extra_domains")
