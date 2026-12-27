from fastapi import APIRouter
from fastapi.responses import JSONResponse
from app.services.readiness import database_readiness

from app.core.config import settings
from app.schemas.health import HealthResponse

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(service=settings.project_name)


@router.get("/ready")
def ready():
    result = database_readiness()
    status_code = 200 if result == {"database": "available", "schema": "current"} else 503
    return JSONResponse(status_code=status_code, content=result)
