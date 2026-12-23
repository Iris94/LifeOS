"""Hunt domain: scheduled searches and their results.

A hunt is one standing search (jobs, offers, deals, providers). The
scheduler tick runs it on its own cadence; results land in
``hunt_entries`` deduplicated by canonical URL, and die with the hunt.
``agent_proposals`` gains the two hunt kinds: an intake question and an
outreach draft proposal.

Revision ID: 0039_hunt
Revises: 0038_drop_nightly_request
Create Date: 2026-12-24

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0039_hunt"
down_revision: Union[str, None] = "0038_drop_nightly_request"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_KINDS_WITH_HUNT = (
    "kind IN ('workout_create', 'workout_update', 'question', 'finance_question', "
    "'playbook_amendment', 'goal_create', 'schedule_event_create', 'goal_extend', "
    "'project_document', 'project_question', 'goal_complete', 'hunt_outreach', "
    "'hunt_question')"
)
_KINDS_WITHOUT_HUNT = (
    "kind IN ('workout_create', 'workout_update', 'question', 'finance_question', "
    "'playbook_amendment', 'goal_create', 'schedule_event_create', 'goal_extend', "
    "'project_document', 'project_question', 'goal_complete')"
)


def upgrade() -> None:
    op.create_table(
        "hunts",
        sa.Column("id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("kind", sa.String(length=30), nullable=False, server_default="custom"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("keywords", pg.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("include_domains", pg.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("exclude_terms", pg.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("geography", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("price_min", sa.Numeric(12, 2), nullable=True),
        sa.Column("price_max", sa.Numeric(12, 2), nullable=True),
        sa.Column("price_currency", sa.String(length=10), nullable=False, server_default=""),
        sa.Column("max_age_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("want_contacts", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("schedule_kind", sa.String(length=20), nullable=False, server_default="weekly"),
        sa.Column("interval_days", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("weekday", sa.Integer(), nullable=True),
        sa.Column("month_day", sa.Integer(), nullable=False, server_default="15"),
        sa.Column("next_due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("last_run_failed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("progress_md", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "goal_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("goals.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('job', 'freelance', 'offer', 'deal', 'provider', 'custom')",
            name="ck_hunts_kind",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'paused', 'done')", name="ck_hunts_status"
        ),
        sa.CheckConstraint(
            "schedule_kind IN ('daily', 'interval', 'weekly', 'monthly_day')",
            name="ck_hunts_schedule_kind",
        ),
        sa.CheckConstraint(
            "interval_days BETWEEN 1 AND 30", name="ck_hunts_interval_days"
        ),
        sa.CheckConstraint(
            "weekday IS NULL OR weekday BETWEEN 0 AND 6", name="ck_hunts_weekday"
        ),
        sa.CheckConstraint(
            "month_day BETWEEN 1 AND 28", name="ck_hunts_month_day"
        ),
        sa.CheckConstraint(
            "max_age_days BETWEEN 1 AND 365", name="ck_hunts_max_age_days"
        ),
        sa.CheckConstraint(
            "(price_min IS NULL OR price_min >= 0) AND (price_max IS NULL OR price_max >= 0)",
            name="ck_hunts_price",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_hunts_status", "hunts", ["status"])
    op.create_table(
        "hunt_entries",
        sa.Column("id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "hunt_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("hunts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(length=30), nullable=False, server_default="result"),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("org", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("url", sa.String(length=1000), nullable=False),
        sa.Column("url_hash", sa.String(length=64), nullable=False),
        sa.Column("source_domain", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("provider", sa.String(length=20), nullable=False, server_default=""),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("snippet", sa.Text(), nullable=False, server_default=""),
        sa.Column("price_amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("price_currency", sa.String(length=10), nullable=False, server_default=""),
        sa.Column("contact_name", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("contact_title", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("contact_email", sa.String(length=320), nullable=False, server_default=""),
        sa.Column("contact_phone", sa.String(length=80), nullable=False, server_default=""),
        sa.Column("contact_url", sa.String(length=1000), nullable=False, server_default=""),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("seen_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="new"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "status IN ('new', 'seen', 'starred', 'dismissed', 'archived')",
            name="ck_hunt_entries_status",
        ),
        sa.ForeignKeyConstraint(["hunt_id"], ["hunts.id"], name="fk_hunt_entries_hunt_id", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("hunt_id", "url_hash", name="uq_hunt_entries_hunt_url"),
    )
    op.create_index("ix_hunt_entries_hunt_id", "hunt_entries", ["hunt_id"])
    op.create_index("ix_hunt_entries_last_seen_at", "hunt_entries", ["last_seen_at"])
    op.drop_constraint("ck_agent_proposals_kind", "agent_proposals", type_="check")
    op.create_check_constraint("ck_agent_proposals_kind", "agent_proposals", _KINDS_WITH_HUNT)


def downgrade() -> None:
    op.execute("DELETE FROM agent_proposals WHERE kind IN ('hunt_outreach', 'hunt_question')")
    op.drop_constraint("ck_agent_proposals_kind", "agent_proposals", type_="check")
    op.create_check_constraint("ck_agent_proposals_kind", "agent_proposals", _KINDS_WITHOUT_HUNT)
    op.drop_index("ix_hunt_entries_last_seen_at", table_name="hunt_entries")
    op.drop_index("ix_hunt_entries_hunt_id", table_name="hunt_entries")
    op.drop_table("hunt_entries")
    op.drop_index("ix_hunts_status", table_name="hunts")
    op.drop_table("hunts")
