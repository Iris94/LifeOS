"""Uniform proposal kinds: goal_create and schedule_event_create.

Revision ID: 0025_proposal_kinds_uniform
Revises: 0024_extra_domains
Create Date: 2026-12-21

"""

from typing import Sequence, Union

from alembic import op

revision: str = "0025_proposal_kinds_uniform"
down_revision: Union[str, None] = "0024_extra_domains"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_WITH_UNIFORM = (
    "kind IN ('workout_create', 'workout_update', 'question', "
    "'finance_question', 'playbook_amendment', 'goal_create', "
    "'schedule_event_create')"
)
_WITHOUT_UNIFORM = (
    "kind IN ('workout_create', 'workout_update', 'question', "
    "'finance_question', 'playbook_amendment')"
)


def upgrade() -> None:
    op.drop_constraint("ck_agent_proposals_kind", "agent_proposals", type_="check")
    op.create_check_constraint(
        "ck_agent_proposals_kind", "agent_proposals", _WITH_UNIFORM
    )


def downgrade() -> None:
    op.execute(
        "DELETE FROM agent_proposals WHERE kind IN "
        "('goal_create', 'schedule_event_create')"
    )
    op.drop_constraint("ck_agent_proposals_kind", "agent_proposals", type_="check")
    op.create_check_constraint(
        "ck_agent_proposals_kind", "agent_proposals", _WITHOUT_UNIFORM
    )
