"""Recorded video sessions and sampled parking results.

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("video_recordings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("facility_id", sa.Integer(), sa.ForeignKey("facilities.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("camera_id", sa.Integer(), sa.ForeignKey("cameras.id", ondelete="RESTRICT")),
        sa.Column("filename", sa.String(200), nullable=False),
        sa.Column("extension", sa.String(5), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("fps", sa.Float(), nullable=False),
        sa.Column("frame_count", sa.Integer(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("error", sa.Text()),
        sa.Column("sampled_frames", sa.Integer(), nullable=False),
        sa.Column("total_spaces", sa.Integer()),
        sa.Column("available", sa.Integer()),
        sa.Column("occupied", sa.Integer()),
        sa.Column("uncertain", sa.Integer()),
        sa.Column("occupancy_percentage", sa.Float()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('uploaded','queued','running','completed','error')", name="ck_recording_status"))
    for col in ("facility_id", "camera_id", "status"):
        op.create_index("ix_video_recordings_" + col, "video_recordings", [col])
    op.create_table("video_recording_frames",
        sa.Column("recording_id", sa.String(36), sa.ForeignKey("video_recordings.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("frame_number", sa.Integer(), primary_key=True),
        sa.Column("video_time_seconds", sa.Float(), nullable=False),
        sa.Column("spaces", sa.JSON(), nullable=False),
        sa.CheckConstraint("frame_number >= 0", name="ck_recording_frame_number"))


def downgrade():
    op.drop_table("video_recording_frames")
    for col in ("status", "camera_id", "facility_id"):
        op.drop_index("ix_video_recordings_" + col, table_name="video_recordings")
    op.drop_table("video_recordings")
