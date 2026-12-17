from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

MEMORY_NOTE_KINDS = ("fact", "preference", "date", "commitment", "decision", "open_loop")


class MemoryNote(Base):
    """One durable fact extracted from Neuro chat by the compression job:
    a preference, an important date, a commitment, a decision or an open
    loop. Notes expire when their date passes; the memory document holds
    the prose, these rows hold the recallable specifics."""

    __tablename__ = "memory_notes"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('fact', 'preference', 'date', 'commitment', 'decision', 'open_loop')",
            name="ck_memory_notes_kind",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    kind: Mapped[str] = mapped_column(String(30), index=True, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source_run_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("agent_runs.id", ondelete="SET NULL"), nullable=True
    )
    confidence: Mapped[int | None] = mapped_column(Integer, nullable=True)
    expires_at: Mapped[date | None] = mapped_column(Date, index=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
