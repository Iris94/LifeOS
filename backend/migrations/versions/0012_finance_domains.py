"""Finance domain links: domain tags on money rows and the on/off table.

Revision ID: 0012_finance_domains
Revises: 0011_schedule
Create Date: 2026-12-18

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0012_finance_domains"
down_revision: Union[str, None] = "0011_schedule"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DOMAINS = "('body', 'goals', 'car', 'schedule')"


def upgrade() -> None:
    op.add_column("transactions", sa.Column("domain", sa.String(length=20), nullable=True))
    op.create_check_constraint(
        "ck_transactions_domain",
        "transactions",
        f"domain IS NULL OR domain IN {DOMAINS}",
    )
    op.create_index("ix_transactions_domain", "transactions", ["domain"])
    op.add_column(
        "finance_monthly_items", sa.Column("domain", sa.String(length=20), nullable=True)
    )
    op.create_check_constraint(
        "ck_finance_monthly_items_domain",
        "finance_monthly_items",
        f"domain IS NULL OR domain IN {DOMAINS}",
    )
    op.create_table(
        "finance_domain_links",
        sa.Column("domain", sa.String(length=20), primary_key=True),
        sa.Column("connected", sa.Boolean(), server_default="false", nullable=False),
        sa.CheckConstraint(f"domain IN {DOMAINS}", name="ck_finance_domain_links_domain"),
    )


def downgrade() -> None:
    op.drop_table("finance_domain_links")
    op.drop_constraint("ck_finance_monthly_items_domain", "finance_monthly_items", type_="check")
    op.drop_column("finance_monthly_items", "domain")
    op.drop_index("ix_transactions_domain", table_name="transactions")
    op.drop_constraint("ck_transactions_domain", "transactions", type_="check")
    op.drop_column("transactions", "domain")
