from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class CouncilSession(Base):
    """One council of all agents (cron, one per quarter on a
    pseudo-random day in the quarter's first 14 days — gaps between
    councils lands in 78–104 days, always four per year).

    ``transcript`` is the full round-by-round discussion as stored
    message dicts ({round, agent_slug, agent_name, domain, kind, text});
    ``summary`` is Neuro's closing synthesis. Only the latest session
    is ever presented: a new council replaces an unseen older one, and
    a viewed council leaves the stage three days after viewing.
    """

    __tablename__ = "council_sessions"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    title: Mapped[str] = mapped_column(String(300), nullable=False, default="", server_default="")
    summary: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    # Bosnian display translations (generated alongside; English above
    # remains the stored original).
    title_bs: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    summary_bs: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    transcript: Mapped[list] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    viewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
