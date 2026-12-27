from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.v1 import require
from app.db import models as m
from app.db.session import get_db
from app.services.sensor_health import facility_sensor_health

router = APIRouter(prefix="/api/v1/sensors", tags=["sensor health"])
DB = Annotated[Session, Depends(get_db)]


@router.get("/health")
def sensor_health(facility_id: Annotated[int, Query(gt=0)], db: DB,
                  silent_after_hours: Annotated[int, Query(ge=1, le=168)] = 2):
    require(db, m.Facility, facility_id)
    try:
        return facility_sensor_health(db, facility_id, silent_after_hours=silent_after_hours)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
