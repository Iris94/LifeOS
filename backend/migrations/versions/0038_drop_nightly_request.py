"""Drop the one-time tonight order column.

Night work is now only the every-night tick (``nightly_enabled``): with
no new commits it costs nothing, and a waiting proposal stops it. The
separate one-time ``nightly_request`` order is gone from the page, the
chat actions and the work API.

Revision ID: 0038_drop_nightly_request
Revises: 0037_proposal_doc_id
Create Date: 2026-12-23

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0038_drop_nightly_request"
down_revision: Union[str, None] = "0037_proposal_doc_id"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_column("projects", "nightly_request")


def downgrade() -> None:
    op.add_column("projects", sa.Column("nightly_request", sa.Text(), nullable=True))
