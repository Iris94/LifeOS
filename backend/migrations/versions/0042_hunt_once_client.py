"""One-time hunts and hunts for clients.

Revision ID: 0042_hunt_once_client
Revises: 0041_project_response
Create Date: 2026-12-24

"""

from typing import Sequence, Union

from alembic import op

revision: str = "0042_hunt_once_client"
down_revision: Union[str, None] = "0041_project_response"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

KINDS = "'job', 'freelance', 'offer', 'deal', 'provider', 'custom'"
SCHEDULES = "'daily', 'interval', 'weekly', 'monthly_day'"


def _checks(kinds: str, schedules: str) -> None:
    op.drop_constraint("ck_hunts_kind", "hunts", type_="check")
    op.create_check_constraint("ck_hunts_kind", "hunts", f"kind IN ({kinds})")
    op.drop_constraint("ck_hunts_schedule_kind", "hunts", type_="check")
    op.create_check_constraint(
        "ck_hunts_schedule_kind", "hunts", f"schedule_kind IN ({schedules})"
    )


def upgrade() -> None:
    _checks(f"{KINDS}, 'client'", f"{SCHEDULES}, 'once'")


def downgrade() -> None:
    op.execute("UPDATE hunts SET kind = 'custom' WHERE kind = 'client'")
    op.execute(
        "UPDATE hunts SET schedule_kind = 'weekly', weekday = 0, status = 'done' "
        "WHERE schedule_kind = 'once'"
    )
    _checks(KINDS, SCHEDULES)
