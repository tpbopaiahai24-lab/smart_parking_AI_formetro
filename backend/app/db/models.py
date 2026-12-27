from datetime import datetime
from enum import StrEnum
from sqlalchemy import Boolean, CheckConstraint, Enum, Float, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, UTCDateTime, utc_now


class SlotStatus(StrEnum):
    available = "available"
    occupied = "occupied"
    unknown = "unknown"


class CameraStatus(StrEnum):
    offline = "offline"
    online = "online"
    error = "error"


class FacilityAccess(StrEnum):
    unknown = "unknown"
    public = "public"
    permit_required = "permit_required"
    private = "private"


class RecordSource(StrEnum):
    cctv = "cctv"
    manual = "manual"
    simulation = "simulation"


class SessionStatus(StrEnum):
    active = "active"
    closed = "closed"


def enum_type(enum_class, name):
    return Enum(enum_class, name=name, native_enum=False, create_constraint=True,
                values_callable=lambda cls: [item.value for item in cls])


class CreatedAt:
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, server_default=func.now())


class Facility(CreatedAt, Base):
    __tablename__ = "facilities"
    __table_args__ = (UniqueConstraint("name", "address", name="uq_facility_name_address"),
        CheckConstraint("access_type IN ('unknown','public','permit_required','private')", name="ck_facility_access"))
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    address: Mapped[str] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    access_type: Mapped[str] = mapped_column(String(15), default="unknown", server_default="unknown")
    accessible: Mapped[bool | None] = mapped_column(Boolean)
    parking_category: Mapped[str | None] = mapped_column(String(50))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    zones: Mapped[list["ParkingZone"]] = relationship(back_populates="facility", passive_deletes="all")
    cameras: Mapped[list["Camera"]] = relationship(back_populates="facility", passive_deletes="all")


class ParkingZone(Base):
    __tablename__ = "parking_zones"
    __table_args__ = (UniqueConstraint("facility_id", "name", "floor", name="uq_zone_facility_name_floor"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    floor: Mapped[str] = mapped_column(String(40))
    description: Mapped[str | None] = mapped_column(Text)
    facility: Mapped["Facility"] = relationship(back_populates="zones")
    slots: Mapped[list["ParkingSlot"]] = relationship(back_populates="zone", passive_deletes="all")


class ParkingSlot(CreatedAt, Base):
    __tablename__ = "parking_slots"
    __table_args__ = (UniqueConstraint("zone_id", "slot_code", name="uq_slot_zone_code"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    zone_id: Mapped[int] = mapped_column(ForeignKey("parking_zones.id", ondelete="RESTRICT"), index=True)
    slot_code: Mapped[str] = mapped_column(String(60))
    vehicle_type: Mapped[str] = mapped_column(String(50))
    status: Mapped[SlotStatus] = mapped_column(enum_type(SlotStatus, "slot_status"), default=SlotStatus.unknown, server_default="unknown", index=True)
    zone: Mapped["ParkingZone"] = relationship(back_populates="slots")
    sessions: Mapped[list["ParkingSession"]] = relationship(back_populates="slot", passive_deletes="all")
    occupancy_records: Mapped[list["OccupancyRecord"]] = relationship(back_populates="slot", passive_deletes="all")


class Camera(CreatedAt, Base):
    __tablename__ = "cameras"
    __table_args__ = (UniqueConstraint("facility_id", "name", name="uq_camera_facility_name"), CheckConstraint("parking_capacity IS NULL OR parking_capacity > 0", name="ck_camera_capacity"))
    id: Mapped[int] = mapped_column(primary_key=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    camera_type: Mapped[str] = mapped_column(String(50))
    stream_url: Mapped[str | None] = mapped_column(Text)
    parking_capacity: Mapped[int | None] = mapped_column()
    status: Mapped[CameraStatus] = mapped_column(enum_type(CameraStatus, "camera_status"), default=CameraStatus.offline, server_default="offline")
    facility: Mapped["Facility"] = relationship(back_populates="cameras")
    occupancy_records: Mapped[list["OccupancyRecord"]] = relationship(back_populates="camera", passive_deletes="all")
    estimates: Mapped[list["CameraOccupancyEstimate"]] = relationship(back_populates="camera", passive_deletes="all")


class Vehicle(CreatedAt, Base):
    __tablename__ = "vehicles"
    id: Mapped[int] = mapped_column(primary_key=True)
    registration_number: Mapped[str] = mapped_column(String(40), unique=True)
    vehicle_type: Mapped[str] = mapped_column(String(50))
    sessions: Mapped[list["ParkingSession"]] = relationship(back_populates="vehicle", passive_deletes="all")


class ParkingSession(Base):
    __tablename__ = "parking_sessions"
    __table_args__ = (
        CheckConstraint("exit_time IS NULL OR exit_time >= entry_time", name="ck_session_time_order"),
        CheckConstraint("(session_status = 'active' AND exit_time IS NULL) OR (session_status = 'closed' AND exit_time IS NOT NULL)", name="ck_session_state"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id", ondelete="RESTRICT"), index=True)
    slot_id: Mapped[int | None] = mapped_column(ForeignKey("parking_slots.id", ondelete="RESTRICT"), index=True)
    entry_time: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, server_default=func.now(), index=True)
    exit_time: Mapped[datetime | None] = mapped_column(UTCDateTime())
    session_status: Mapped[SessionStatus] = mapped_column(enum_type(SessionStatus, "session_status"), default=SessionStatus.active, server_default="active")
    vehicle: Mapped["Vehicle"] = relationship(back_populates="sessions")
    slot: Mapped["ParkingSlot | None"] = relationship(back_populates="sessions")


class OccupancyRecord(Base):
    __tablename__ = "occupancy_records"
    __table_args__ = (CheckConstraint("confidence IS NULL OR (confidence >= 0 AND confidence <= 1)", name="ck_occupancy_confidence"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    slot_id: Mapped[int] = mapped_column(ForeignKey("parking_slots.id", ondelete="RESTRICT"), index=True)
    camera_id: Mapped[int | None] = mapped_column(ForeignKey("cameras.id", ondelete="RESTRICT"), index=True)
    occupied: Mapped[bool] = mapped_column(Boolean)
    confidence: Mapped[float | None] = mapped_column(Float)
    source: Mapped[RecordSource] = mapped_column(enum_type(RecordSource, "record_source"))
    recorded_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, server_default=func.now(), index=True)
    slot: Mapped["ParkingSlot"] = relationship(back_populates="occupancy_records")
    camera: Mapped["Camera | None"] = relationship(back_populates="occupancy_records")

# A vehicle and a slot can each have at most one active session.
from sqlalchemy import Index, text

Index("uq_active_session_vehicle", ParkingSession.vehicle_id, unique=True,
      postgresql_where=text("session_status = 'active'"), sqlite_where=text("session_status = 'active'"))
Index("uq_active_session_slot", ParkingSession.slot_id, unique=True,
      postgresql_where=text("session_status = 'active'"), sqlite_where=text("session_status = 'active'"))


class CameraOccupancyEstimate(Base):
    __tablename__ = "camera_occupancy_estimates"
    __table_args__ = (
        CheckConstraint("capacity > 0 AND parked_count >= 0 AND raw_parked_count >= 0", name="ck_estimate_counts"),
        CheckConstraint("source_kind IN ('upload', 'rtsp')", name="ck_estimate_source"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="RESTRICT"), index=True)
    run_id: Mapped[str] = mapped_column(String(36), index=True)
    source_kind: Mapped[str] = mapped_column(String(10))
    capacity: Mapped[int] = mapped_column()
    parked_count: Mapped[int] = mapped_column()
    raw_parked_count: Mapped[int] = mapped_column()
    video_time_seconds: Mapped[float] = mapped_column(Float)
    observed_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, server_default=func.now(), index=True)
    camera: Mapped["Camera"] = relationship(back_populates="estimates")


# Phase 4 geometry and history are independent of legacy slot records.
from sqlalchemy import JSON, UniqueConstraint


class DetectedParkingSpace(Base):
    __tablename__ = "detected_parking_spaces"
    __table_args__ = (CheckConstraint("status IN ('available', 'occupied', 'uncertain')", name="ck_detected_space_status"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="RESTRICT"), index=True)
    polygon: Mapped[list] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(12))
    detection_confidence: Mapped[float] = mapped_column(Float)
    occupancy_confidence: Mapped[float | None] = mapped_column(Float)
    last_observed_at: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)


class ParkingSpaceResult(Base):
    __tablename__ = "parking_space_results"
    video_time_seconds: Mapped[float] = mapped_column(Float)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="RESTRICT"), index=True)
    run_id: Mapped[str] = mapped_column(String(36), index=True)
    observed_at: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)


class ParkingSpaceHistory(Base):
    __tablename__ = "parking_space_history"
    __table_args__ = (UniqueConstraint("result_id", "space_id", name="uq_space_result_history"),
                      CheckConstraint("status IN ('available', 'occupied', 'uncertain')", name="ck_space_history_status"))
    id: Mapped[int] = mapped_column(primary_key=True)
    result_id: Mapped[str] = mapped_column(ForeignKey("parking_space_results.id", ondelete="RESTRICT"), index=True)
    space_id: Mapped[str] = mapped_column(ForeignKey("detected_parking_spaces.id", ondelete="RESTRICT"), index=True)
    polygon: Mapped[list] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(12))
    detection_confidence: Mapped[float] = mapped_column(Float)
    occupancy_confidence: Mapped[float | None] = mapped_column(Float)
    observed_at: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)
