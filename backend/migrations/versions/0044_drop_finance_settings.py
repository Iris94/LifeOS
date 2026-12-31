"""Drop the legacy finance_settings table.

Unused since 0007 ("no longer used by the code but left in place"):
no model or service reads it. The clean-slate wipe of 2026-12-31
surfaced its one leftover test-phase row; dropping the table keeps
the schema honest. Downgrade recreates it empty with the 0006 shape.

Revision ID: 0044_drop_finance_settings
Revises: 0043_memory_import_kind
Create Date: 2026-12-31

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0044_drop_finance_settings"
down_revision: Union[str, None] = "0043_memory_import_kind"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_table("finance_settings")


def downgrade() -> None:
    op.create_table(
        "finance_settings",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "suggestions_enabled", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
        sa.Column("learning_started_at", sa.Date(), nullable=True),
        sa.Column("learning_until", sa.Date(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
