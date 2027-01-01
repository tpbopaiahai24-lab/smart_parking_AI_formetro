"""Add bay layouts, occupancy snapshots, marked bays and vehicle counts for recordings.

Revision ID: 0009
Revises: 0008
"""
from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("bay_layouts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("facility_id", sa.Integer(), sa.ForeignKey("facilities.id", ondelete="CASCADE"), nullable=False),
        sa.Column("camera_id", sa.Integer(), sa.ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("bays", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("facility_id", "name", name="uq_bay_layout_name"))
    op.create_index("ix_bay_layouts_facility_id", "bay_layouts", ["facility_id"])
    op.create_index("ix_bay_layouts_camera_id", "bay_layouts", ["camera_id"])
    op.create_table("occupancy_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("facility_id", sa.Integer(), sa.ForeignKey("facilities.id", ondelete="CASCADE"), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("available", sa.Integer(), nullable=False),
        sa.Column("occupied", sa.Integer(), nullable=False),
        sa.Column("uncertain", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(10), nullable=False),
        sa.UniqueConstraint("facility_id", "observed_at", name="uq_snapshot_facility_time"),
        sa.CheckConstraint("available >= 0 AND occupied >= 0 AND uncertain >= 0", name="ck_snapshot_counts"),
        sa.CheckConstraint("source IN ('import','operator')", name="ck_snapshot_source"))
    op.add_column("video_recordings", sa.Column("bays", sa.JSON(), nullable=True))
    op.add_column("video_recordings", sa.Column("vehicle_count", sa.Integer(), nullable=True))
    op.add_column("video_recording_frames", sa.Column("vehicles", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("video_recording_frames", "vehicles")
    op.drop_column("video_recordings", "vehicle_count")
    op.drop_column("video_recordings", "bays")
    op.drop_table("occupancy_snapshots")
    op.drop_index("ix_bay_layouts_camera_id", "bay_layouts")
    op.drop_index("ix_bay_layouts_facility_id", "bay_layouts")
    op.drop_table("bay_layouts")
