from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    ARRAY,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Project(Base):
    """One coding project, from an idea to done.

    ``title`` and ``description`` are the user's own words; no agent changes
    them. ``progress_md`` is where the project stands: the agent keeps it up
    to date through Python and the user may correct it. The repository is
    optional, an idea does not need one.
    ``last_seen_sha`` is how far the agent has read the tracked branch."""

    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint(
            "status IN ('idea', 'shaping', 'active', 'paused', 'done')",
            name="ck_projects_status",
        ),
        CheckConstraint("budget_bam IS NULL OR budget_bam > 0", name="ck_projects_budget"),
        # One project per repository; deleting a project frees its repository.
        UniqueConstraint("repo_full_name", name="uq_projects_repo_full_name"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    progress_md: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    # The text before the agent's last rewrite, so it can be taken back.
    progress_previous_md: Mapped[str] = mapped_column(
        Text, default="", server_default="", nullable=False
    )
    progress_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(20), default="idea", server_default="idea", index=True, nullable=False
    )
    color_key: Mapped[str | None] = mapped_column(String(20), nullable=True)
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    budget_bam: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    goal_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("goals.id", ondelete="SET NULL"), nullable=True
    )
    # Other domains that see this project in their inbox and reviews.
    extra_domains: Mapped[list[str]] = mapped_column(
        ARRAY(String(20)), default=list, server_default="{}", nullable=False
    )
    repo_full_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    repo_branch: Mapped[str] = mapped_column(
        String(200), default="main", server_default="main", nullable=False
    )
    nightly_enabled: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    # A commit, or without a repository a hash of the idea (repository.idea_mark).
    last_seen_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Set while the agent works and refreshed at every step, so a crashed run
    # is recognised by its age. The note is how the last run ended.
    work_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    work_note: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    work_failed: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ProjectDocument(Base):
    """One architecture version of a project, written once.

    ``draft`` is still being written (``outline`` holds the chapters, those
    with text are finished, so an interrupted night continues), ``pending``
    waits for the user on the Overview, ``published`` is a file in the
    repository. ``version`` is assigned only on publishing.

    The text (``content_md``, ``outline``, ``request``) is here only until the
    user decides; then it is cleared and lives in the repository alone. A
    project without a repository keeps its accepted text here (``path`` is
    empty then) and ``response_md`` is what was answered to it."""

    __tablename__ = "project_documents"
    __table_args__ = (
        CheckConstraint("mode IN ('deep', 'quick')", name="ck_project_documents_mode"),
        CheckConstraint(
            "status IN ('draft', 'pending', 'published', 'rejected')",
            name="ck_project_documents_status",
        ),
        UniqueConstraint("project_id", "version", name="uq_project_documents_version"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    mode: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="draft", server_default="draft", index=True, nullable=False
    )
    request: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    outline: Mapped[dict] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb"), nullable=False
    )
    content_md: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    response_md: Mapped[str] = mapped_column(
        Text, default="", server_default="", nullable=False
    )
    items: Mapped[list] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb"), nullable=False
    )
    path: Mapped[str | None] = mapped_column(String(300), nullable=True)
    # The commit the version was written against, and the one that added it.
    base_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    commit_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
