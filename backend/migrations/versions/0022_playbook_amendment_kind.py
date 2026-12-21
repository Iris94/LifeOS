"""Allow playbook_amendment proposals (accepted amendments append to
agents_specs/playbooks/<domain>.amendments.md via services.proposals).

Revision ID: 0022_playbook_amendment_kind
Revises: 0021_car_gps_trips
Create Date: 2026-12-21

"""

from typing import Sequence, Union

from alembic import op

revision: str = "0022_playbook_amendment_kind"
down_revision: Union[str, None] = "0021_car_gps_trips"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_WITH_AMENDMENT = (
    "kind IN ('workout_create', 'workout_update', 'question', "
    "'finance_question', 'playbook_amendment')"
)
_WITHOUT_AMENDMENT = (
    "kind IN ('workout_create', 'workout_update', 'question', "
    "'finance_question')"
)


def upgrade() -> None:
    op.drop_constraint("ck_agent_proposals_kind", "agent_proposals", type_="check")
    op.create_check_constraint(
        "ck_agent_proposals_kind", "agent_proposals", _WITH_AMENDMENT
    )


def downgrade() -> None:
    op.execute(
        "DELETE FROM agent_proposals WHERE kind = 'playbook_amendment'"
    )
    op.drop_constraint("ck_agent_proposals_kind", "agent_proposals", type_="check")
    op.create_check_constraint(
        "ck_agent_proposals_kind", "agent_proposals", _WITHOUT_AMENDMENT
    )
