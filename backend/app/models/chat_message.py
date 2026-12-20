from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class ChatMessage(Base):
    """One stored chat turn for the UI history (one thread per agent,
    split into conversations by ``conversation_id``).

    This table is the only place full message text lives long-term:
    ``agent_runs`` keeps just enough to audit the call (see the slim
    persist input in api/chat.py), and rows older than the retention
    window are compressed into memory/domain documents, then deleted.
    ``subagent_summary`` holds a delegated domain agent's short summary
    on the final Neuro reply that used it (the dialogue itself is not
    stored). Rows written before conversations existed carry the
    per-agent legacy conversation id from migration 0014."""

    __tablename__ = "chat_messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name="ck_chat_messages_role"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    conversation_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), index=True, nullable=True
    )
    agent_slug: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    subagent_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    run_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("agent_runs.id", ondelete="SET NULL"), index=True, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True, nullable=False)
