"""Bosnian display translations for council sessions.

English remains the stored/generated original (title, summary,
transcript text); ``*_bs`` fields and per-message ``text_bs`` carry
the Bosnian rendering shown in the UI.

Revision ID: 0028_council_bosnian
Revises: 0027_council_sessions
Create Date: 2026-12-21

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0028_council_bosnian"
down_revision: Union[str, None] = "0027_council_sessions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "council_sessions",
        sa.Column("title_bs", sa.Text(), server_default="", nullable=False),
    )
    op.add_column(
        "council_sessions",
        sa.Column("summary_bs", sa.Text(), server_default="", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("council_sessions", "summary_bs")
    op.drop_column("council_sessions", "title_bs")
