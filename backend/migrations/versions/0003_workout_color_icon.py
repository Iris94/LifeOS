"""Workout colour and icon keys on templates and logs.

Templates get nullable ``color_key`` / ``icon_key`` so a workout can be
personalised; logs copy both at log time (the same snapshot principle as
``workout_name``), so history keeps its colour after the template changes
or is deleted. Existing rows stay null (no tint, no icon).

Revision ID: 0003_workout_color_icon
Revises: 0002_body_and_agent_domains
Create Date: 2026-12-16

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_workout_color_icon"
down_revision: Union[str, None] = "0002_body_and_agent_domains"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLORS = "('gold', 'red', 'orange', 'yellow', 'green', 'teal', 'blue', 'violet', 'rose', 'slate')"
ICONS = "('dumbbell', 'flame', 'timer', 'pulse', 'footprints', 'bike', 'zap', 'target', 'mountain')"


def upgrade() -> None:
    for table in ("workout_templates", "workout_logs"):
        op.add_column(table, sa.Column("color_key", sa.String(length=20), nullable=True))
        op.add_column(table, sa.Column("icon_key", sa.String(length=30), nullable=True))
        op.create_check_constraint(
            f"ck_{table}_color_key",
            table,
            f"color_key IS NULL OR color_key IN {COLORS}",
        )
        op.create_check_constraint(
            f"ck_{table}_icon_key",
            table,
            f"icon_key IS NULL OR icon_key IN {ICONS}",
        )


def downgrade() -> None:
    for table in ("workout_logs", "workout_templates"):
        op.drop_constraint(f"ck_{table}_icon_key", table, type_="check")
        op.drop_constraint(f"ck_{table}_color_key", table, type_="check")
        op.drop_column(table, "icon_key")
        op.drop_column(table, "color_key")
