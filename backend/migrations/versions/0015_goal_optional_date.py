"""Goals: target_date becomes optional (chat-first goals may have no deadline).

Revision ID: 0015_goal_optional_date
Revises: 0014_chat_conversations
Create Date: 2026-12-19

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0015_goal_optional_date"
down_revision: Union[str, None] = "0014_chat_conversations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column("goals", "target_date", existing_type=sa.Date(), nullable=True)


def downgrade() -> None:
    op.alter_column("goals", "target_date", existing_type=sa.Date(), nullable=False)
