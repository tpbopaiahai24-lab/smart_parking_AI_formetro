from fastapi import APIRouter

from app.core.config import settings

router = APIRouter(prefix="/api/v1/privacy", tags=["privacy"])


@router.get("/report")
def privacy_report():
    days = settings.privacy_recording_retention_days
    return {
        "automatic_recording_retention_days": days,
        "automatic_recording_retention_enabled": days > 0,
        "recordings": "Expired uploaded CCTV files and sampled frame records are removed by the backend worker; active jobs are excluded.",
        "plate_ocr": "One-time request processing; images and recognized text are not persisted.",
        "local_car_finder": "Saved levels, notes, photos, and motion summaries are stored in this browser only and expire using the selected local retention period.",
        "limits": "Retention is not an account access control. This app does not yet provide authenticated user accounts or a verified identity provider.",
    }
