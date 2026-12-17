from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, Integer, String, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class WorkoutTemplate(Base):
    """A workout plan the user created (or an agent later will). The planned
    exercises are JSON: [{"exercise_id", "name", "mode": "reps"|"time",
    "sets", "reps", "duration_sec", "weight_kg"}]. Done workouts keep their
    own copy in workout_logs and survive this row being deleted."""

    __tablename__ = "workout_templates"
    __table_args__ = (
        CheckConstraint(
            "environment IN ('home', 'calisthenics', 'gym')",
            name="ck_workout_templates_environment",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    environment: Mapped[str] = mapped_column(String(20), nullable=False)
    # Personalisation keys (validated by the API literals and a CHECK):
    # the card gradient tint and the icon shown next to the title.
    color_key: Mapped[str | None] = mapped_column(String(20), nullable=True)
    icon_key: Mapped[str | None] = mapped_column(String(30), nullable=True)
    is_timed: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    duration_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    exercises: Mapped[list] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb"), nullable=False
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
