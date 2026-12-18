from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, Date, DateTime, String, Text, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class ScheduleNote(Base):
    """A short note under the calendar, added/closed by Herald from
    conversation and analysis — never typed in by the user. ``on_date``
    is optional; undated notes simply stay open until closed."""

    __tablename__ = "schedule_notes"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    on_date: Mapped[date | None] = mapped_column(Date, index=True, nullable=True)
    done: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
