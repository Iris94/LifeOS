"""More identity colours, for projects too.

The colour checks only get wider and ``projects`` gets a nullable column, so
older code keeps working until a row really wears a new colour.

Revision ID: 0034_identity_colors
Revises: 0033_projects
Create Date: 2026-12-23

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0034_identity_colors"
down_revision: Union[str, None] = "0033_projects"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW = ("clay", "wine", "cobalt", "petrol", "pine", "olive")
OLD_AGENT = ("orange", "teal", "amber", "violet", "rose", "blue")
PALETTE = OLD_AGENT + ("red", "green", "yellow", "slate") + NEW
OLD_WORKOUT = (
    "gold", "red", "orange", "yellow", "green", "teal", "blue", "violet", "rose", "slate",
)


def _check(table: str, colors: tuple[str, ...], replace: bool = True) -> None:
    name = f"ck_{table}_color_key"
    if replace:
        op.drop_constraint(name, table, type_="check")
    allowed = ", ".join(f"'{color}'" for color in colors)
    op.create_check_constraint(name, table, f"color_key IS NULL OR color_key IN ({allowed})")


def upgrade() -> None:
    _check("agents", PALETTE)
    for table in ("workout_templates", "workout_logs"):
        _check(table, OLD_WORKOUT + NEW)
    op.add_column("projects", sa.Column("color_key", sa.String(20), nullable=True))
    _check("projects", PALETTE, replace=False)


def downgrade() -> None:
    op.drop_constraint("ck_projects_color_key", "projects", type_="check")
    op.drop_column("projects", "color_key")
    gone = ", ".join(f"'{color}'" for color in PALETTE if color not in OLD_AGENT)
    op.execute(f"UPDATE agents SET color_key = NULL WHERE color_key IN ({gone})")
    _check("agents", OLD_AGENT)
    new = ", ".join(f"'{color}'" for color in NEW)
    for table in ("workout_templates", "workout_logs"):
        op.execute(f"UPDATE {table} SET color_key = NULL WHERE color_key IN ({new})")
        _check(table, OLD_WORKOUT)
