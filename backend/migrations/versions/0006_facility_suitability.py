"""Add explicit operational suitability metadata.

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("facilities") as batch:
        batch.add_column(sa.Column("access_type", sa.String(15), nullable=False, server_default="unknown"))
        batch.add_column(sa.Column("accessible", sa.Boolean(), nullable=True))
        batch.add_column(sa.Column("parking_category", sa.String(50), nullable=True))
        batch.create_check_constraint("ck_facility_access",
            "access_type IN ('unknown','public','permit_required','private')")


def downgrade():
    with op.batch_alter_table("facilities") as batch:
        batch.drop_constraint("ck_facility_access", type_="check")
        batch.drop_column("parking_category")
        batch.drop_column("accessible")
        batch.drop_column("access_type")
