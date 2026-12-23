"""The projects domain: projects, their architecture versions, integrations.

Everything is additive. The domain and kind checks only get wider, so code
that does not know projects yet keeps working on the same database.

Revision ID: 0033_projects
Revises: 0032_finance_yearly_cadence
Create Date: 2026-12-23

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0033_projects"
down_revision: Union[str, None] = "0032_finance_yearly_cadence"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_DOMAINS = "'body', 'goals', 'finances', 'car', 'schedule'"
OLD_LINKABLE = "'body', 'goals', 'car', 'schedule'"
OLD_KINDS = (
    "'workout_create', 'workout_update', 'question', 'finance_question', "
    "'playbook_amendment', 'goal_create', 'schedule_event_create', 'goal_extend'"
)
NEW_KINDS = f"{OLD_KINDS}, 'project_document', 'project_question', 'goal_complete'"


def _domain_checks(domains: str, linkable: str) -> None:
    for table, name, allowed in (
        ("goals", "ck_goals_domain", domains),
        ("schedule_events", "ck_schedule_events_domain", domains),
        ("transactions", "ck_transactions_domain", linkable),
    ):
        op.drop_constraint(name, table, type_="check")
        op.create_check_constraint(name, table, f"domain IS NULL OR domain IN ({allowed})")


def _proposal_kinds(kinds: str) -> None:
    op.drop_constraint("ck_agent_proposals_kind", "agent_proposals", type_="check")
    op.create_check_constraint(
        "ck_agent_proposals_kind", "agent_proposals", f"kind IN ({kinds})"
    )


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        )
        for name in ("created_at", "updated_at")
    ]


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("progress_md", sa.Text(), server_default="", nullable=False),
        sa.Column("progress_previous_md", sa.Text(), server_default="", nullable=False),
        sa.Column("progress_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(20), server_default="idea", nullable=False),
        sa.Column("target_date", sa.Date(), nullable=True),
        sa.Column("budget_bam", sa.Numeric(10, 2), nullable=True),
        sa.Column(
            "goal_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("goals.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "extra_domains", postgresql.ARRAY(sa.String(20)), server_default="{}", nullable=False
        ),
        sa.Column("repo_full_name", sa.String(200), nullable=True),
        sa.Column("repo_branch", sa.String(200), server_default="main", nullable=False),
        sa.Column("nightly_enabled", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("nightly_request", sa.Text(), nullable=True),
        sa.Column("last_seen_sha", sa.String(64), nullable=True),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("work_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("work_note", sa.Text(), server_default="", nullable=False),
        sa.Column("work_failed", sa.Boolean(), server_default="false", nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "status IN ('idea', 'shaping', 'active', 'paused', 'done')",
            name="ck_projects_status",
        ),
        sa.CheckConstraint("budget_bam IS NULL OR budget_bam > 0", name="ck_projects_budget"),
    )
    op.create_index("ix_projects_status", "projects", ["status"])

    op.create_table(
        "project_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("mode", sa.String(10), nullable=False),
        sa.Column("status", sa.String(20), server_default="draft", nullable=False),
        sa.Column("request", sa.Text(), server_default="", nullable=False),
        sa.Column(
            "outline", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
        sa.Column("content_md", sa.Text(), server_default="", nullable=False),
        sa.Column(
            "items", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column("path", sa.String(300), nullable=True),
        sa.Column("base_sha", sa.String(64), nullable=True),
        sa.Column("commit_sha", sa.String(64), nullable=True),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        *_timestamps(),
        sa.CheckConstraint("mode IN ('deep', 'quick')", name="ck_project_documents_mode"),
        sa.CheckConstraint(
            "status IN ('draft', 'pending', 'published', 'rejected')",
            name="ck_project_documents_status",
        ),
        sa.UniqueConstraint("project_id", "version", name="uq_project_documents_version"),
    )
    op.create_index("ix_project_documents_project_id", "project_documents", ["project_id"])
    op.create_index("ix_project_documents_status", "project_documents", ["status"])

    op.create_table(
        "integrations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("kind", sa.String(30), nullable=False, unique=True),
        sa.Column("secret_encrypted", sa.Text(), nullable=False),
        sa.Column(
            "config", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
        sa.Column("status", sa.String(20), server_default="untested", nullable=False),
        sa.Column("last_error", sa.Text(), server_default="", nullable=False),
        sa.Column("last_tested_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("kind IN ('github', 'exa', 'tavily')", name="ck_integrations_kind"),
        sa.CheckConstraint(
            "status IN ('untested', 'ok', 'error')", name="ck_integrations_status"
        ),
    )

    # The domain tag alone does not say which project the money was for.
    for table in ("transactions", "finance_monthly_items"):
        op.add_column(
            table, sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=True)
        )
        op.create_foreign_key(
            f"fk_{table}_project_id", table, "projects", ["project_id"], ["id"],
            ondelete="SET NULL",
        )
    op.create_index("ix_transactions_project_id", "transactions", ["project_id"])

    _domain_checks(f"{OLD_DOMAINS}, 'projects'", f"{OLD_LINKABLE}, 'projects'")
    _proposal_kinds(NEW_KINDS)


def downgrade() -> None:
    op.execute(
        "DELETE FROM agent_proposals WHERE kind IN "
        "('project_document', 'project_question', 'goal_complete')"
    )
    for table in ("goals", "schedule_events", "transactions"):
        op.execute(f"UPDATE {table} SET domain = NULL WHERE domain = 'projects'")
    _proposal_kinds(OLD_KINDS)
    _domain_checks(OLD_DOMAINS, OLD_LINKABLE)
    op.drop_index("ix_transactions_project_id", table_name="transactions")
    for table in ("finance_monthly_items", "transactions"):
        op.drop_constraint(f"fk_{table}_project_id", table, type_="foreignkey")
        op.drop_column(table, "project_id")
    op.drop_table("integrations")
    op.drop_table("project_documents")
    op.drop_table("projects")
