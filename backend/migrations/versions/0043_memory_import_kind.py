"""Add the memory_import proposal kind.

A conversation imported from another AI assistant is extracted into
durable memory notes; accepting the proposal saves them to Neuro's
memory (and routes domain-tagged notes into that agent's inbox).

Revision ID: 0043_memory_import_kind
Revises: 0042_hunt_once_client
Create Date: 2026-12-31

"""

from typing import Sequence, Union

from alembic import op

revision: str = "0043_memory_import_kind"
down_revision: Union[str, None] = "0042_hunt_once_client"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OLD = (
    "kind IN ('workout_create', 'workout_update', 'question', 'finance_question', "
    "'playbook_amendment', 'goal_create', 'schedule_event_create', 'goal_extend', "
    "'project_document', 'project_question', 'goal_complete', 'hunt_outreach', "
    "'hunt_question')"
)
_NEW = (
    "kind IN ('workout_create', 'workout_update', 'question', 'finance_question', "
    "'playbook_amendment', 'goal_create', 'schedule_event_create', 'goal_extend', "
    "'project_document', 'project_question', 'goal_complete', 'hunt_outreach', "
    "'hunt_question', 'memory_import')"
)


def upgrade() -> None:
    op.drop_constraint("ck_agent_proposals_kind", "agent_proposals", type_="check")
    op.create_check_constraint("ck_agent_proposals_kind", "agent_proposals", _NEW)


def downgrade() -> None:
    op.execute("DELETE FROM agent_proposals WHERE kind = 'memory_import'")
    op.drop_constraint("ck_agent_proposals_kind", "agent_proposals", type_="check")
    op.create_check_constraint("ck_agent_proposals_kind", "agent_proposals", _OLD)
