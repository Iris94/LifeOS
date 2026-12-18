"""Optional agent card colour key.

Agents get a nullable ``color_key`` (theme chart-token keys) so a worker
agent's card can carry its colour. Null means no tint (light grey card).
Neuro always stays null — its gold belongs to the avatar, not to a card.

Revision ID: 0008_agent_color
Revises: 0007_finances_monthly
Create Date: 2026-12-18

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0008_agent_color"
down_revision: Union[str, None] = "0007_finances_monthly"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLORS = "('orange', 'teal', 'amber', 'violet', 'rose', 'blue')"


def upgrade() -> None:
    op.add_column("agents", sa.Column("color_key", sa.String(length=20), nullable=True))
    op.create_check_constraint(
        "ck_agents_color_key",
        "agents",
        f"color_key IS NULL OR color_key IN {COLORS}",
    )


def downgrade() -> None:
    op.drop_constraint("ck_agents_color_key", "agents", type_="check")
    op.drop_column("agents", "color_key")
