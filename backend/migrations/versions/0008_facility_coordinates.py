"""Add optional coordinates for weather-aware arrival forecasts.

Revision ID: 0008
Revises: 0007
"""
from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("facilities", sa.Column("latitude", sa.Float(), nullable=True))
    op.add_column("facilities", sa.Column("longitude", sa.Float(), nullable=True))


def downgrade():
    op.drop_column("facilities", "longitude")
    op.drop_column("facilities", "latitude")
