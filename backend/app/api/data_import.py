"""Import past occupancy from a spreadsheet or data file."""
from typing import Annotated
import json
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import delete, func, insert, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from app.api.v1 import require
from app.db.layouts import OccupancySnapshot
from app.db.models import Facility
from app.db.session import get_db
from app.services import data_import as service

router = APIRouter(prefix="/api/v1/data-import", tags=["data import"])
DB = Annotated[Session, Depends(get_db)]
MAX_BYTES = 60 * 1024 * 1024
ROLES = set(service.NAMES)


def analyse(body, columns, timezone, capacity, day_first):
    kind, header, rows = service.read_table(body)
    chosen = columns if columns is not None else service.guess_columns(header, rows)
    answer = {"format": kind, "columns": header, "mapping": chosen, "rows": len(rows), "problem": None, "shape": None,
              "sample": [[None if v is None else str(v)[:60] for v in r] for r in rows[:5]], "snapshots": 0,
              "skipped": {}, "notes": [], "start": None, "end": None, "average_percentage": None}
    try:
        shape, snapshots, skipped, notes = service.convert(header, rows, chosen, timezone, capacity, day_first)
    except service.ImportProblem as exc:
        return {**answer, "problem": str(exc)}, []
    if not snapshots:
        return {**answer, "shape": shape, "skipped": dict(skipped), "problem": "No usable rows were found."}, []
    known = sum(s[1] + s[2] for s in snapshots)
    return {**answer, "shape": shape, "snapshots": len(snapshots), "skipped": dict(skipped), "notes": notes,
            "start": snapshots[0][0], "end": snapshots[-1][0],
            "average_percentage": 100 * sum(s[2] for s in snapshots) / known if known else None}, snapshots


def store(db, facility_id, snapshots):
    """Importing the same period again replaces it, so nothing is counted twice."""
    times = [s[0] for s in snapshots]
    for i in range(0, len(times), 500):
        db.execute(delete(OccupancySnapshot).where(OccupancySnapshot.facility_id == facility_id,
                                                   OccupancySnapshot.observed_at.in_(times[i:i + 500])))
    for i in range(0, len(snapshots), 5000):
        db.execute(insert(OccupancySnapshot), [dict(facility_id=facility_id, observed_at=t, available=a, occupied=o,
                                                    uncertain=u, source="import") for t, a, o, u in snapshots[i:i + 5000]])
    db.commit()


@router.post("")
async def import_data(request: Request, db: DB, facility_id: Annotated[int, Query(gt=0)],
                      save: bool = False, timezone: Annotated[str, Query(max_length=64)] = "UTC",
                      capacity: Annotated[int | None, Query(gt=0, le=100000)] = None,
                      day_first: bool | None = None,
                      mapping: Annotated[str | None, Query(max_length=2000, description="JSON: role to column name")] = None):
    """Send the file as the request body. With save=false nothing is stored and you get a preview."""
    await run_in_threadpool(require, db, Facility, facility_id)
    columns = None
    if mapping:
        try:
            columns = json.loads(mapping)
        except ValueError:
            columns = None
        if not isinstance(columns, dict) or not set(columns) <= ROLES or not all(isinstance(v, str) for v in columns.values()):
            raise HTTPException(422, "Invalid column mapping.")
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_BYTES:
            raise HTTPException(413, "File is larger than the 60 MB limit.")
        chunks.append(chunk)
    try:
        answer, snapshots = await run_in_threadpool(analyse, b"".join(chunks), columns, timezone, capacity, day_first)
    except service.ImportProblem as exc:
        raise HTTPException(422, str(exc)) from None
    if save:
        if answer["problem"]:
            raise HTTPException(422, answer["problem"])
        await run_in_threadpool(store, db, facility_id, snapshots)
    return {**answer, "saved": save}


@router.get("/facilities/{facility_id}")
def imported(facility_id: int, db: DB):
    require(db, Facility, facility_id)
    count, start, end = db.execute(select(func.count(), func.min(OccupancySnapshot.observed_at), func.max(OccupancySnapshot.observed_at))
        .where(OccupancySnapshot.facility_id == facility_id, OccupancySnapshot.source == "import")).one()
    return {"snapshots": count, "start": start, "end": end}


@router.delete("/facilities/{facility_id}", status_code=204)
def remove_imported(facility_id: int, db: DB):
    require(db, Facility, facility_id)
    db.execute(delete(OccupancySnapshot).where(OccupancySnapshot.facility_id == facility_id, OccupancySnapshot.source == "import"))
    db.commit()
