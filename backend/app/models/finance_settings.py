from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, Date, DateTime, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class FinanceSettings(Base):
    """Singleton finance behaviour settings (one row).

    ``suggestions_enabled`` is the production switch for agent proposals:
    while the learning window runs (first 90 days of real data) the
    finance agent only reports opinions to Neuro. Flip the boolean (or
    let ``learning_until`` pass) to enable proposal kinds later — see
    services/finances/reviews.py for the commented roadmap."""

    __tablename__ = "finance_settings"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    suggestions_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    learning_started_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    learning_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
