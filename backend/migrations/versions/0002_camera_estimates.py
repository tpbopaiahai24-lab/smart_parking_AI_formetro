"""Camera capacity and aggregate occupancy estimates.

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("cameras") as batch:
        batch.add_column(sa.Column("parking_capacity", sa.Integer(), nullable=True))
        batch.create_check_constraint("ck_camera_capacity", "parking_capacity IS NULL OR parking_capacity > 0")
    op.create_table(
        "camera_occupancy_estimates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("camera_id", sa.Integer(), sa.ForeignKey("cameras.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("source_kind", sa.String(10), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("parked_count", sa.Integer(), nullable=False),
        sa.Column("raw_parked_count", sa.Integer(), nullable=False),
        sa.Column("video_time_seconds", sa.Float(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("capacity > 0 AND parked_count >= 0 AND raw_parked_count >= 0", name="ck_estimate_counts"),
        sa.CheckConstraint("source_kind IN ('upload', 'rtsp')", name="ck_estimate_source"),
    )
    for column in ("camera_id", "run_id", "observed_at"):
        op.create_index(f"ix_camera_occupancy_estimates_{column}", "camera_occupancy_estimates", [column])


def downgrade():
    op.drop_table("camera_occupancy_estimates")
    with op.batch_alter_table("cameras") as batch:
        batch.drop_constraint("ck_camera_capacity", type_="check")
        batch.drop_column("parking_capacity")
