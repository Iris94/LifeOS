"""Store accepted playbook amendments in the database (FIXES.md F11).

Amendments used to append to a gitignored
``agents_specs/playbooks/<key>.amendments.md`` file: that fails on the
server (the directory is mounted read-only) and an acceptance only ever
existed on the machine that accepted it. They now live in
``playbook_amendments``, one row per accepted proposal, and the engine
loads them right after the base playbook file, which stays in the repo.

Backfill: every already-applied ``playbook_amendment`` proposal becomes a
row (its payload text is the same text the old file append wrote), so the
local ``*.amendments.md`` files are carried over without a manual step.

Revision ID: 0035_playbook_amendments
Revises: 0034_identity_colors
Create Date: 2026-12-23

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0035_playbook_amendments"
down_revision: Union[str, None] = "0034_identity_colors"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "playbook_amendments",
        sa.Column("id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("domain_key", sa.String(length=50), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column(
            "proposal_id",
            pg.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "domain_key IN ('neuro', 'body', 'finances', 'car', 'goals', "
            "'schedule', 'projects')",
            name="ck_playbook_amendments_domain_key",
        ),
        sa.ForeignKeyConstraint(
            ["proposal_id"],
            ["agent_proposals.id"],
            name="fk_playbook_amendments_proposal_id",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("proposal_id", name="uq_playbook_amendments_proposal_id"),
    )
    op.create_index(
        "ix_playbook_amendments_domain_key",
        "playbook_amendments",
        ["domain_key"],
    )
    op.execute(
        """
        INSERT INTO playbook_amendments (id, domain_key, text, proposal_id, created_at)
        SELECT gen_random_uuid(), domain, payload ->> 'amendment', id,
               COALESCE(decided_at, created_at)
        FROM agent_proposals
        WHERE kind = 'playbook_amendment'
          AND status = 'applied'
          AND COALESCE(payload ->> 'amendment', '') <> ''
        """
    )


def downgrade() -> None:
    op.drop_index("ix_playbook_amendments_domain_key", table_name="playbook_amendments")
    op.drop_table("playbook_amendments")
