from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class ChatPendingAction(Base):
    """One delegated chat action group awaiting (or having received) the
    user's decision.

    Inferred financial/destructive actions are stored as ``pending``
    and applied only on confirm — from this exact payload, without a
    second LLM call. Low-risk inferred actions (a birthday mentioned
    in passing) apply immediately and are stored as ``applied_auto``
    with the created resource ids, so the chat card can undo them.
    Explicit imperatives apply immediately and leave no row.
    """

    __tablename__ = "chat_pending_actions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'applied', 'applied_auto', 'dismissed', 'undone', 'failed')",
            name="ck_chat_pending_actions_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    conversation_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), index=True, nullable=True
    )
    agent_slug: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    domain: Mapped[str | None] = mapped_column(String(50), nullable=True)
    kind: Mapped[str] = mapped_column(String(64), nullable=False, default="chat_action")
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, default="", nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default="pending", index=True, nullable=False
    )
    run_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("agent_runs.id", ondelete="SET NULL"), nullable=True
    )
    applied_resource_ids: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
