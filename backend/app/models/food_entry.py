from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Date, DateTime, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class FoodEntry(Base):
    """What the user ate, written as plain text for a period of at most
    31 days. The optional body-agent analysis lives in `analysis` (JSON) and
    Neuro's comment in `neuro_comment`; the entry itself is never touched by
    a failed analysis."""

    __tablename__ = "food_entries"
    __table_args__ = (
        CheckConstraint(
            "eaten_to >= eaten_from AND eaten_to - eaten_from <= 31",
            name="ck_food_entries_period",
        ),
        CheckConstraint(
            "analysis_status IN ('none', 'pending', 'done', 'failed')",
            name="ck_food_entries_analysis_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    eaten_from: Mapped[date] = mapped_column(Date, nullable=False)
    eaten_to: Mapped[date] = mapped_column(Date, nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    analysis_status: Mapped[str] = mapped_column(
        String(20), default="none", server_default="none", nullable=False
    )
    analysis: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    analysis_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    neuro_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    analysis_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_by: Mapped[str] = mapped_column(
        String(100), default="user", server_default="user", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
