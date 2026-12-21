"""Add the goal_extend proposal kind.

The goals daily job deterministically proposes extending overdue open
goals (accept applies through the goals service like every other kind).

Revision ID: 0030_goal_extend_proposal_kind
Revises: 0029_event_goal_extra_domains
Create Date: 2026-12-21

"""

from typing import Sequence, Union

from alembic import op

revision: str = "0030_goal_extend_proposal_kind"
down_revision: Union[str, None] = "0029_event_goal_extra_domains"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OLD = (
    "kind IN ('workout_create', 'workout_update', 'question', 'finance_question', "
    "'playbook_amendment', 'goal_create', 'schedule_event_create')"
)
_NEW = (
    "kind IN ('workout_create', 'workout_update', 'question', 'finance_question', "
    "'playbook_amendment', 'goal_create', 'schedule_event_create', 'goal_extend')"
)


def upgrade() -> None:
    op.drop_constraint("ck_agent_proposals_kind", "agent_proposals", type_="check")
    op.create_check_constraint("ck_agent_proposals_kind", "agent_proposals", _NEW)


def downgrade() -> None:
    op.drop_constraint("ck_agent_proposals_kind", "agent_proposals", type_="check")
    op.create_check_constraint("ck_agent_proposals_kind", "agent_proposals", _OLD)
