"""Chat conversations: group messages into sessions per agent.

Revision ID: 0014_chat_conversations
Revises: 0013_chat_messages
Create Date: 2026-12-19

"""

from typing import Sequence, Union
from uuid import NAMESPACE_URL, uuid5

import sqlalchemy as sa
from alembic import op

revision: str = "0014_chat_conversations"
down_revision: Union[str, None] = "0013_chat_messages"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "chat_messages",
        sa.Column("conversation_id", sa.dialects.postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_index(
        "ix_chat_messages_conversation_id", "chat_messages", ["conversation_id"]
    )
    # Legacy threads: one deterministic conversation per agent slug.
    bind = op.get_bind()
    slugs = bind.execute(sa.text("SELECT DISTINCT agent_slug FROM chat_messages")).scalars().all()
    for slug in slugs:
        legacy_id = uuid5(NAMESPACE_URL, f"lifeos-legacy-chat-{slug}")
        bind.execute(
            sa.text(
                "UPDATE chat_messages SET conversation_id = :cid WHERE agent_slug = :slug"
            ),
            {"cid": legacy_id, "slug": slug},
        )


def downgrade() -> None:
    op.drop_index("ix_chat_messages_conversation_id", table_name="chat_messages")
    op.drop_column("chat_messages", "conversation_id")
