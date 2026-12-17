from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class WorkoutLog(Base):
    """A workout the user actually did: a copy of the template's name,
    environment and exercises at log time, with the real sets. Deleting the
    template only nulls template_id; the history stays."""

    __tablename__ = "workout_logs"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    template_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("workout_templates.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    workout_name: Mapped[str] = mapped_column(String(120), nullable=False)
    environment: Mapped[str] = mapped_column(String(20), nullable=False)
    # Copied from the template at log time, like workout_name: history keeps
    # its colour/icon even if the template is recoloured or deleted.
    color_key: Mapped[str | None] = mapped_column(String(20), nullable=True)
    icon_key: Mapped[str | None] = mapped_column(String(30), nullable=True)
    is_timed: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    performed_on: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    duration_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    exercises: Mapped[list] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb"), nullable=False
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(
        String(100), default="user", server_default="user", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
