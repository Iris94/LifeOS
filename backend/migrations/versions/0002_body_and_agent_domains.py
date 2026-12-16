"""Body tables (workout_templates, workout_logs, food_entries) and the
agent domain/instructions columns.

Only additions: the migration is safe to run on the shared database while
the previous code is still deployed — old code keeps working with the new
columns because everything added here is nullable or has a default.

Revision ID: 0002_body_and_agent_domains
Revises: 0001_initial
Create Date: 2026-12-16

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0002_body_and_agent_domains"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("agents", sa.Column("domain", sa.String(length=50), nullable=True))
    op.add_column("agents", sa.Column("instructions", sa.Text(), nullable=True))
    op.alter_column(
        "agents", "md_spec_path", existing_type=sa.String(length=500), nullable=True
    )
    op.create_check_constraint(
        "ck_agents_instructions_or_md_spec_path",
        "agents",
        "instructions IS NOT NULL OR md_spec_path IS NOT NULL",
    )
    op.create_index("ix_agents_domain", "agents", ["domain"])

    op.create_table(
        "workout_templates",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("environment", sa.String(length=20), nullable=False),
        sa.Column(
            "is_timed", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
        sa.Column("duration_sec", sa.Integer(), nullable=True),
        sa.Column(
            "exercises",
            postgresql.JSONB(),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_by", sa.String(length=100), server_default="user", nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "environment IN ('home', 'calisthenics', 'gym')",
            name="ck_workout_templates_environment",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "workout_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("template_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("workout_name", sa.String(length=120), nullable=False),
        sa.Column("environment", sa.String(length=20), nullable=False),
        sa.Column(
            "is_timed", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
        sa.Column("performed_on", sa.Date(), nullable=False),
        sa.Column("duration_sec", sa.Integer(), nullable=True),
        sa.Column(
            "exercises",
            postgresql.JSONB(),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_by", sa.String(length=100), server_default="user", nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["template_id"], ["workout_templates.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_workout_logs_template_id", "workout_logs", ["template_id"])
    op.create_index("ix_workout_logs_performed_on", "workout_logs", ["performed_on"])
    op.create_table(
        "food_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("eaten_from", sa.Date(), nullable=False),
        sa.Column("eaten_to", sa.Date(), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column(
            "analysis_status",
            sa.String(length=20),
            server_default="none",
            nullable=False,
        ),
        sa.Column("analysis", postgresql.JSONB(), nullable=True),
        sa.Column("analysis_error", sa.Text(), nullable=True),
        sa.Column("neuro_comment", sa.Text(), nullable=True),
        sa.Column("analysis_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_by", sa.String(length=100), server_default="user", nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "eaten_to >= eaten_from AND eaten_to - eaten_from <= 31",
            name="ck_food_entries_period",
        ),
        sa.CheckConstraint(
            "analysis_status IN ('none', 'pending', 'done', 'failed')",
            name="ck_food_entries_analysis_status",
        ),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    # md_spec_path becomes mandatory again only when no agent lives from its
    # instructions alone; refuse rather than lose such an agent's spec.
    # (Skipped when generating offline SQL: there is no database to ask.)
    if not context.is_offline_mode():
        without_file = op.get_bind().execute(
            sa.text("SELECT COUNT(*) FROM agents WHERE md_spec_path IS NULL")
        ).scalar()
        if without_file:
            raise RuntimeError(
                "Cannot downgrade: agents without an md_spec_path exist "
                f"({without_file}); give them a spec file first."
            )

    op.drop_table("food_entries")
    op.drop_table("workout_logs")
    op.drop_table("workout_templates")
    op.drop_index("ix_agents_domain", table_name="agents")
    op.drop_constraint(
        "ck_agents_instructions_or_md_spec_path", "agents", type_="check"
    )
    op.alter_column(
        "agents", "md_spec_path", existing_type=sa.String(length=500), nullable=False
    )
    op.drop_column("agents", "instructions")
    op.drop_column("agents", "domain")
