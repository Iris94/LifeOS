"""The response to a version of a project that has no repository.

Revision ID: 0041_project_response
Revises: 0040_groq_integration
Create Date: 2026-12-24

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0041_project_response"
down_revision: Union[str, None] = "0040_groq_integration"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "project_documents",
        sa.Column("response_md", sa.Text(), server_default="", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("project_documents", "response_md")
