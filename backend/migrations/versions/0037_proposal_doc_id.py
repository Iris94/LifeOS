"""Repair project_document proposals whose payload carries no real id.

The quick path proposed a version before the new document was flushed,
so the payload stored the text ``"None"`` instead of the document's UUID
(the preview then failed UUID validation, and Accept would have too).
Point each such pending proposal at the project's pending document.
The downgrade cannot un-repair data, so it does nothing.

Revision ID: 0037_proposal_doc_id
Revises: 0036_project_repo_unique
Create Date: 2026-12-23

"""

from typing import Sequence, Union

from alembic import op

revision: str = "0037_proposal_doc_id"
down_revision: Union[str, None] = "0036_project_repo_unique"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_UUID = r"'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'"


def upgrade() -> None:
    op.execute(
        f"""
        UPDATE agent_proposals p
        SET payload = payload || jsonb_build_object('document_id', (
            SELECT d.id::text FROM project_documents d
            WHERE d.project_id = (p.payload ->> 'project_id')::uuid
              AND d.status = 'pending'
            ORDER BY d.created_at DESC
            LIMIT 1
        ))
        WHERE p.kind = 'project_document'
          AND p.status = 'pending'
          AND COALESCE(p.payload ->> 'document_id', '') !~* {_UUID}
          AND EXISTS (
              SELECT 1 FROM project_documents d
              WHERE d.project_id = (p.payload ->> 'project_id')::uuid
                AND d.status = 'pending'
          )
        """
    )


def downgrade() -> None:
    pass
