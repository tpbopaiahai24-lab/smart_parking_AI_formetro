from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Request

from app.services.plate_reader import recognize_plate_crop, recognize_plate_frame

router = APIRouter(prefix="/api/v1/plates", tags=["privacy-sensitive plate OCR"])
MAX_IMAGE_BYTES = 5 * 1024 * 1024
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}


@router.post("/recognize-crop")
async def recognize_crop(request: Request, x_privacy_consent: Annotated[str | None, Header()] = None):
    if x_privacy_consent != "true":
        raise HTTPException(400, "Explicit consent is required before plate OCR.")
    if request.headers.get("content-type", "").split(";")[0].lower() not in IMAGE_TYPES:
        raise HTTPException(415, "Upload a JPEG, PNG, or WebP cropped plate image.")
    body = await request.body()
    if not body or len(body) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "Image must be between 1 byte and 5 MB.")
    try:
        return recognize_plate_crop(body)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except Exception as exc:
        if exc.__class__.__name__ == "TesseractNotFoundError":
            raise HTTPException(503, "Tesseract OCR is not installed on the backend host.") from None
        raise


@router.post("/recognize-frame")
async def recognize_frame(request: Request, x_privacy_consent: Annotated[str | None, Header()] = None):
    if x_privacy_consent != "true":
        raise HTTPException(400, "Explicit consent is required before plate OCR.")
    if request.headers.get("content-type", "").split(";")[0].lower() not in IMAGE_TYPES:
        raise HTTPException(415, "Upload a JPEG, PNG, or WebP frame.")
    body = await request.body()
    if not body or len(body) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "Image must be between 1 byte and 5 MB.")
    try:
        return recognize_plate_frame(body)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except Exception as exc:
        if exc.__class__.__name__ == "TesseractNotFoundError":
            raise HTTPException(503, "Tesseract OCR is not installed on the backend host.") from None
        raise
