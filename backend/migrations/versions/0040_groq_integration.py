"""Groq (speech to text) becomes an allowed integration kind.

Revision ID: 0040_groq_integration
Revises: 0039_hunt
Create Date: 2026-12-24

"""

from typing import Sequence, Union

from alembic import op

revision: str = "0040_groq_integration"
down_revision: Union[str, None] = "0039_hunt"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("ck_integrations_kind", "integrations", type_="check")
    op.create_check_constraint(
        "ck_integrations_kind", "integrations", "kind IN ('github', 'exa', 'tavily', 'groq')"
    )


def downgrade() -> None:
    op.execute("DELETE FROM integrations WHERE kind = 'groq'")
    op.drop_constraint("ck_integrations_kind", "integrations", type_="check")
    op.create_check_constraint(
        "ck_integrations_kind", "integrations", "kind IN ('github', 'exa', 'tavily')"
    )
