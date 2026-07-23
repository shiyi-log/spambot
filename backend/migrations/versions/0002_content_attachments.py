"""Add versioned attachment paths to managed replies."""

import sqlalchemy as sa
from alembic import op

revision = "0002_content_attachments"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    version_columns = {column["name"] for column in inspector.get_columns("content_versions")}
    draft_columns = {column["name"] for column in inspector.get_columns("content_drafts")}
    if "attachment_path" not in version_columns:
        op.add_column("content_versions", sa.Column("attachment_path", sa.Text(), nullable=True))
    if "attachment_path" not in draft_columns:
        op.add_column("content_drafts", sa.Column("attachment_path", sa.Text(), nullable=True))


def downgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    draft_columns = {column["name"] for column in inspector.get_columns("content_drafts")}
    version_columns = {column["name"] for column in inspector.get_columns("content_versions")}
    if "attachment_path" in draft_columns:
        op.drop_column("content_drafts", "attachment_path")
    if "attachment_path" in version_columns:
        op.drop_column("content_versions", "attachment_path")
