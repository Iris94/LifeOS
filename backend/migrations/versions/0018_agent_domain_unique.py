"""One worker agent per domain: partial unique index on agents.domain.

Revision ID: 0018_agent_domain_unique
Revises: 0017_drop_finance_links
Create Date: 2026-12-20

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0018_agent_domain_unique"
down_revision: Union[str, None] = "0017_drop_finance_links"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "uq_agents_worker_domain",
        "agents",
        ["domain"],
        unique=True,
        postgresql_where=sa.text("domain IS NOT NULL AND role = 'worker'"),
    )


def downgrade() -> None:
    op.drop_index("uq_agents_worker_domain", table_name="agents")
