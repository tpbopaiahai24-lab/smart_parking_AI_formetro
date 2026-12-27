"""Scheduled deletion for old completed CCTV recordings and their frame files."""
from datetime import timedelta
import logging
import shutil
from threading import Event, Thread

from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.core.config import settings
from app.db.base import utc_now
from app.db.recordings import Recording
from app.db.session import session_factory
from app.services.recorded_video import recording_config

log = logging.getLogger(__name__)


def delete_expired_recordings(days: int | None = None) -> int:
    days = settings.privacy_recording_retention_days if days is None else days
    if days <= 0 or not settings.database_url:
        return 0
    cutoff = utc_now() - timedelta(days=days)
    factory = session_factory()
    with factory() as db:
        ids = db.scalars(select(Recording.id).where(
            Recording.status.in_(("uploaded", "completed", "error")),
            func.coalesce(Recording.finished_at, Recording.created_at) < cutoff)).all()
        if not ids:
            return 0
        db.execute(delete(Recording).where(Recording.id.in_(ids),
            Recording.status.in_(("uploaded", "completed", "error"))))
        db.commit()
    root = recording_config().root
    for recording_id in ids:
        try:
            shutil.rmtree(root / recording_id, ignore_errors=True)
        except OSError:
            log.exception("Could not remove expired recording files")
    return len(ids)


def retention_loop(stop: Event, interval_seconds: int = 3600):
    while not stop.is_set():
        try:
            count = delete_expired_recordings()
            if count:
                log.info("Privacy retention deleted %s expired CCTV recordings", count)
        except (SQLAlchemyError, ValueError, OSError):
            log.exception("Privacy retention pass failed; it will retry later")
        if stop.wait(interval_seconds):
            break


def start_retention_worker():
    stop = Event()
    thread = Thread(target=retention_loop, args=(stop,), name="privacy-recording-retention", daemon=True)
    thread.start()
    return stop, thread
