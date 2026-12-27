from datetime import datetime
from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, UTCDateTime, utc_now


class PersonalParkingSession(Base):
    """Personal records are separate from the legacy shared vehicle sessions."""
    __tablename__ = "personal_parking_sessions"
    __table_args__ = (
        CheckConstraint("(status = 'active' AND ended_at IS NULL) OR (status = 'completed' AND ended_at IS NOT NULL)", name="ck_personal_parking_state"),
        CheckConstraint("ended_at IS NULL OR ended_at >= started_at", name="ck_personal_parking_times"),
        Index("ix_personal_parking_owner_started", "owner_ref", "started_at"),
        Index("uq_personal_parking_active_vehicle", "owner_ref", "vehicle_key", unique=True,
              postgresql_where=text("status = 'active'"), sqlite_where=text("status = 'active'")),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_ref: Mapped[str] = mapped_column(String(255), nullable=False)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id", ondelete="RESTRICT"), index=True)
    zone_id: Mapped[int | None] = mapped_column(ForeignKey("parking_zones.id", ondelete="RESTRICT"), index=True)
    slot_id: Mapped[int | None] = mapped_column(ForeignKey("parking_slots.id", ondelete="RESTRICT"), index=True)
    nickname: Mapped[str | None] = mapped_column(String(80))
    vehicle_key: Mapped[str] = mapped_column(String(255), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime())
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    status: Mapped[str] = mapped_column(String(12), default="active", server_default="active")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, onupdate=utc_now, server_default=func.now())
    facility: Mapped["Facility"] = relationship()
    zone: Mapped["ParkingZone | None"] = relationship()
    slot: Mapped["ParkingSlot | None"] = relationship()


from app.db.models import Facility, ParkingZone, ParkingSlot  # noqa: E402, F401
