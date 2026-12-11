"""Scope document deduplication to shared content or to the restricted uploader.

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("documents") as batch:
        batch.drop_constraint(op.f("uq_documents_knowledge_base_id_content_hash"), type_="unique")
    op.create_index(
        "uq_documents_shared_content",
        "documents",
        ["knowledge_base_id", "content_hash"],
        unique=True,
        postgresql_where=sa.text("restricted IS FALSE"),
        sqlite_where=sa.text("restricted IS 0"),
    )
    op.create_index(
        "uq_documents_restricted_content",
        "documents",
        ["knowledge_base_id", "uploader_id", "content_hash"],
        unique=True,
        postgresql_where=sa.text("restricted IS TRUE"),
        sqlite_where=sa.text("restricted IS 1"),
    )


def downgrade() -> None:
    # Adding the old constraint fails atomically if different scopes now contain copies.
    with op.batch_alter_table("documents") as batch:
        batch.create_unique_constraint(
            op.f("uq_documents_knowledge_base_id_content_hash"),
            ["knowledge_base_id", "content_hash"],
        )
    op.drop_index("uq_documents_restricted_content", table_name="documents")
    op.drop_index("uq_documents_shared_content", table_name="documents")
