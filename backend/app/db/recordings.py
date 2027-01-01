from datetime import datetime
from sqlalchemy import BigInteger, CheckConstraint, Float, ForeignKey, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.services.media import is_image
from app.db.base import Base, UTCDateTime, utc_now


class Recording(Base):
    __tablename__ = "video_recordings"
    __table_args__ = (CheckConstraint("status IN ('uploaded','queued','running','completed','error')", name="ck_recording_status"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id", ondelete="RESTRICT"), index=True)
    camera_id: Mapped[int | None] = mapped_column(ForeignKey("cameras.id", ondelete="RESTRICT"), index=True)
    filename: Mapped[str] = mapped_column(String(200))
    extension: Mapped[str] = mapped_column(String(5))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    fps: Mapped[float] = mapped_column(Float)
    frame_count: Mapped[int]
    width: Mapped[int]
    height: Mapped[int]
    status: Mapped[str] = mapped_column(String(12), default="uploaded", index=True)
    error: Mapped[str | None] = mapped_column(Text)
    sampled_frames: Mapped[int] = mapped_column(default=0)
    total_spaces: Mapped[int | None]
    available: Mapped[int | None]
    occupied: Mapped[int | None]
    uncertain: Mapped[int | None]
    occupancy_percentage: Mapped[float | None] = mapped_column(Float)
    bays: Mapped[list | None] = mapped_column(JSON)            # operator-marked outlines used for this analysis
    vehicle_count: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
    capture_started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    @property
    def media_kind(self):
        return "photo" if is_image(self.extension) else "video"

    @property
    def bay_count(self):
        return len(self.bays or [])


class RecordingFrame(Base):
    __tablename__ = "video_recording_frames"
    __table_args__ = (CheckConstraint("frame_number >= 0", name="ck_recording_frame_number"),)
    recording_id: Mapped[str] = mapped_column(ForeignKey("video_recordings.id", ondelete="CASCADE"), primary_key=True)
    frame_number: Mapped[int] = mapped_column(primary_key=True)
    video_time_seconds: Mapped[float] = mapped_column(Float)
    spaces: Mapped[list] = mapped_column(JSON)
    vehicles: Mapped[list | None] = mapped_column(JSON)
