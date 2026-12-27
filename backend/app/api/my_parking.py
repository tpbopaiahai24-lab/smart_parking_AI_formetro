from typing import Annotated
from fastapi import APIRouter, Body, Depends, HTTPException, Query
from pydantic import AwareDatetime
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.schemas.my_parking import PersonalSessionCreate, PersonalSessionComplete, PersonalSessionRead, PersonalSessionPage, ParkingState
from app.services import my_parking as service

router = APIRouter(prefix="/api/v1/my-parking/sessions", tags=["my parking"])
DB = Annotated[Session, Depends(get_db)]


def current_parking_owner() -> str:
    """Integration point for an authenticated identity provider. No provider exists yet."""
    raise HTTPException(503, "My Parking requires an authenticated user identity provider")


Owner = Annotated[str, Depends(current_parking_owner)]


def call(operation, *args, **kwargs):
    try:
        return operation(*args, **kwargs)
    except service.ParkingError as exc:
        raise HTTPException(exc.status, exc.detail) from None


@router.post("", response_model=PersonalSessionRead, status_code=201)
def create(payload: PersonalSessionCreate, db: DB, owner: Owner):
    return call(service.create_session, db, owner, payload)


@router.get("", response_model=PersonalSessionPage)
def history(db: DB, owner: Owner, limit: Annotated[int, Query(ge=1, le=100)] = 50,
            offset: Annotated[int, Query(ge=0)] = 0, status: ParkingState | None = None,
            nickname: Annotated[str | None, Query(max_length=80)] = None,
            start: AwareDatetime | None = None, end: AwareDatetime | None = None,
            facility_id: Annotated[int | None, Query(gt=0)] = None):
    return call(service.list_sessions, db, owner, limit=limit, offset=offset, status=status,
                nickname=nickname, start=start, end=end, facility_id=facility_id)


@router.get("/current", response_model=list[PersonalSessionRead])
def current(db: DB, owner: Owner):
    items = []
    while True:
        page = call(service.list_sessions, db, owner, limit=100, offset=len(items), status="active")
        items.extend(page["items"])
        if len(items) >= page["total"] or not page["items"]:
            return items


@router.get("/{session_id}", response_model=PersonalSessionRead)
def retrieve(session_id: int, db: DB, owner: Owner):
    return call(service.get_session, db, owner, session_id)


@router.patch("/{session_id}/complete", response_model=PersonalSessionRead)
def complete(session_id: int, db: DB, owner: Owner,
             payload: PersonalSessionComplete = Body(default=PersonalSessionComplete())):
    return call(service.complete_session, db, owner, session_id, payload.ended_at)


@router.delete("/{session_id}", status_code=204)
def delete(session_id: int, db: DB, owner: Owner):
    call(service.delete_session, db, owner, session_id)
