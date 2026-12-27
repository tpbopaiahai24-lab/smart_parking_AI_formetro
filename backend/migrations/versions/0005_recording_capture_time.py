"""Store explicitly supplied recording capture time.

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("video_recordings", sa.Column("capture_started_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column("video_recordings", "capture_started_at")
