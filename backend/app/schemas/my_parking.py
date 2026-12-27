from datetime import datetime
from typing import Annotated, Literal
from pydantic import AwareDatetime, Field, StringConstraints
from app.schemas.domain import Input, Output, PositiveId

Nickname = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Notes = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
ParkingState = Literal["active", "completed"]


class PersonalSessionCreate(Input):
    facility_id: PositiveId
    zone_id: PositiveId | None = None
    slot_id: PositiveId | None = None
    nickname: Nickname | None = None
    notes: Notes | None = None
    started_at: AwareDatetime


class PersonalSessionComplete(Input):
    ended_at: AwareDatetime | None = None


class PersonalSessionRead(Output):
    id: int
    facility_id: int
    zone_id: int | None
    slot_id: int | None
    nickname: str | None
    notes: str | None
    started_at: datetime
    ended_at: datetime | None
    status: ParkingState
    created_at: datetime
    updated_at: datetime


class PersonalSessionPage(Output):
    items: list[PersonalSessionRead]
    total: int
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
