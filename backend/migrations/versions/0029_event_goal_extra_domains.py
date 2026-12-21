"""Multi-domain visibility for schedule events and goals.

Schedule events and goals gain the same ``extra_domains`` array finance
transactions already carry (primary ``domain`` owns counting; extras are
visibility for other domains' assemblers, inbox facts and on-demand
analysis). The goals domain check also gains ``schedule`` so a goal can
be tagged for the calendar domain like every other domain.

Revision ID: 0029_event_goal_extra_domains
Revises: 0028_council_bosnian
Create Date: 2026-12-21

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0029_event_goal_extra_domains"
down_revision: Union[str, None] = "0028_council_bosnian"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for table in ("schedule_events", "goals"):
        op.add_column(
            table,
            sa.Column(
                "extra_domains",
                sa.ARRAY(sa.String(length=20)),
                server_default="{}",
                nullable=False,
            ),
        )
    op.drop_constraint("ck_goals_domain", "goals", type_="check")
    op.create_check_constraint(
        "ck_goals_domain",
        "goals",
        "domain IS NULL OR domain IN ('body', 'goals', 'finances', 'car', 'schedule')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_goals_domain", "goals", type_="check")
    op.create_check_constraint(
        "ck_goals_domain",
        "goals",
        "domain IS NULL OR domain IN ('body', 'goals', 'finances', 'car')",
    )
    for table in ("schedule_events", "goals"):
        op.drop_column(table, "extra_domains")
