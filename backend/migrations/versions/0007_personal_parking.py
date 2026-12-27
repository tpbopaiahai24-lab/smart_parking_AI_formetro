"""Add personal parking records, separate from legacy vehicle sessions.

Revision ID: 0007
Revises: 0006
"""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("personal_parking_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("owner_ref", sa.String(255), nullable=False),
        sa.Column("facility_id", sa.Integer(), sa.ForeignKey("facilities.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("zone_id", sa.Integer(), sa.ForeignKey("parking_zones.id", ondelete="RESTRICT")),
        sa.Column("slot_id", sa.Integer(), sa.ForeignKey("parking_slots.id", ondelete="RESTRICT")),
        sa.Column("nickname", sa.String(80)),
        sa.Column("vehicle_key", sa.String(255), nullable=False),
        sa.Column("notes", sa.Text()),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("status", sa.String(12), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("(status = 'active' AND ended_at IS NULL) OR (status = 'completed' AND ended_at IS NOT NULL)", name="ck_personal_parking_state"),
        sa.CheckConstraint("ended_at IS NULL OR ended_at >= started_at", name="ck_personal_parking_times"))
    for column in ("facility_id", "zone_id", "slot_id"):
        op.create_index("ix_personal_parking_sessions_" + column, "personal_parking_sessions", [column])
    op.create_index("ix_personal_parking_owner_started", "personal_parking_sessions", ["owner_ref", "started_at"])
    op.create_index("uq_personal_parking_active_vehicle", "personal_parking_sessions", ["owner_ref", "vehicle_key"],
                    unique=True, postgresql_where=sa.text("status = 'active'"), sqlite_where=sa.text("status = 'active'"))


def downgrade():
    op.drop_table("personal_parking_sessions")
