"""Saved bay outlines per camera view, and facility-level occupancy snapshots."""
from datetime import datetime
from sqlalchemy import CheckConstraint, ForeignKey, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base, UTCDateTime, utc_now


class BayLayout(Base):
    __tablename__ = "bay_layouts"
    __table_args__ = (UniqueConstraint("facility_id", "name", name="uq_bay_layout_name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id", ondelete="CASCADE"), index=True)
    camera_id: Mapped[int | None] = mapped_column(ForeignKey("cameras.id", ondelete="SET NULL"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    bays: Mapped[list] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, onupdate=utc_now)


class OccupancySnapshot(Base):
    """Whole-facility counts at one moment: imported from a file, or saved when an operator updates a bay."""
    __tablename__ = "occupancy_snapshots"
    __table_args__ = (UniqueConstraint("facility_id", "observed_at", name="uq_snapshot_facility_time"),
                      CheckConstraint("available >= 0 AND occupied >= 0 AND uncertain >= 0", name="ck_snapshot_counts"),
                      CheckConstraint("source IN ('import','operator')", name="ck_snapshot_source"))
    id: Mapped[int] = mapped_column(primary_key=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id", ondelete="CASCADE"))
    observed_at: Mapped[datetime] = mapped_column(UTCDateTime())
    available: Mapped[int]
    occupied: Mapped[int]
    uncertain: Mapped[int] = mapped_column(default=0)
    source: Mapped[str] = mapped_column(String(10))
