from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PlaybookAmendment(Base):
    """One user-accepted playbook amendment (docs/FIXES.md F11).

    The base playbook stays a file in the repo
    (``agents_specs/playbooks/<key>.md``); amendments accepted at runtime
    live here instead of a gitignored ``<key>.amendments.md`` file, so an
    acceptance on production applies on the server and both laptops (one
    shared database) instead of only on the machine that accepted it.
    ``proposal_id`` is unique (nullable for rows carried over without a
    proposal): accepting the same proposal twice can never duplicate.
    """

    __tablename__ = "playbook_amendments"
    __table_args__ = (
        CheckConstraint(
            "domain_key IN ('neuro', 'body', 'finances', 'car', 'goals', 'schedule', 'projects')",
            name="ck_playbook_amendments_domain_key",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    domain_key: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    proposal_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("agent_proposals.id", ondelete="SET NULL"),
        unique=True,
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
