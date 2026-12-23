"""One project per repository.

A repository can be linked to only one project: the picker disables
repositories another project already holds, and the services reject a
second link. The unique constraint is the backstop for races. Existing
duplicates (there are none expected) keep the link on the oldest project
and lose it on the newer ones. NULLs stay multiple, as Postgres treats
them as distinct.

Revision ID: 0036_project_repo_unique
Revises: 0035_playbook_amendments
Create Date: 2026-12-23

"""

from typing import Sequence, Union

from alembic import op

revision: str = "0036_project_repo_unique"
down_revision: Union[str, None] = "0035_playbook_amendments"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE projects p
        SET repo_full_name = NULL
        WHERE p.repo_full_name IS NOT NULL
          AND EXISTS (
              SELECT 1 FROM projects o
              WHERE o.repo_full_name = p.repo_full_name
                AND (o.created_at, o.id::text) < (p.created_at, p.id::text)
          )
        """
    )
    op.create_unique_constraint(
        "uq_projects_repo_full_name", "projects", ["repo_full_name"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_projects_repo_full_name", "projects", type_="unique")
