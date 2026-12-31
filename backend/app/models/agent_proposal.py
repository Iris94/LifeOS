from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class AgentProposal(Base):
    """A validated, structured proposal from a domain agent that the user
    can accept or reject. Agents never apply their own proposals: accepting
    calls the existing domain services (see services/proposals.py).
    ``base_snapshot`` is the template as proposed against, so an update
    whose base changed in the meantime conflicts instead of overwriting."""

    __tablename__ = "agent_proposals"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('workout_create', 'workout_update', 'question', 'finance_question', 'playbook_amendment', 'goal_create', 'schedule_event_create', 'goal_extend', 'project_document', 'project_question', 'goal_complete', 'hunt_outreach', 'hunt_question', 'memory_import')",
            name="ck_agent_proposals_kind",
        ),
        CheckConstraint(
            "status IN ('pending', 'accepted', 'rejected', 'applied')",
            name="ck_agent_proposals_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    domain: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    agent_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True
    )
    run_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("agent_runs.id", ondelete="SET NULL"), nullable=True
    )
    report_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("agent_reports.id", ondelete="SET NULL"), nullable=True
    )
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"), nullable=False)
    base_template_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("workout_templates.id", ondelete="SET NULL"), nullable=True
    )
    base_snapshot: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending", index=True, nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    applied_resource_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    presented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    user_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
